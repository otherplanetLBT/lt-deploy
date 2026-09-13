"""
site_app.py — Longboard Technology API server (Render)

In production, Render serves /api/* only. The static surfaces
(Tools index + both generator pages + shared.css/js) are hosted on
Netlify at tools.longboardtechnology.com, which transparently proxies
/api/* back here via deploy/Tools/_redirects (status 200 = same-origin
proxy, so the page-side fetch calls just hit /api/... with no CORS
plumbing).

Routes:
    /api/health                    GET  -> 200 'ok' (warmup/cold-start ping)
    /api/log-event                 POST -> 204 (forwards usage event to Sheet)
    /api/pivot-cup/generate        POST -> STL bytes
    /api/riser-pad/library         GET  -> JSON list of library style objects
    /api/riser-pad/slice           POST -> STL bytes

Local dev: `python site_app.py` (or Run Flask.bat) registers an extra
batch of static-fallback routes inside the __main__ block, pointing at
../Tools/. Those let localhost:5000 serve the full site (static + API,
single origin) without standing up a separate static server. Production
gunicorn imports this module and never enters __main__, so those routes
do not ship.
"""

import io
import os
import re
import math
import sys

import requests
from flask import Flask, request, jsonify, send_file, send_from_directory

BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
ASSETS    = os.path.join(BASE_DIR, 'assets')

# Make ./generators importable
sys.path.insert(0, BASE_DIR)
from generators import pivot_cup
from generators import riser_pad as rp


# -- Riser pad master STL registry --------------------------------------------
RISER_STL_DIR = os.path.join(ASSETS, 'riser-pad-stls')

# The three defaults are hardcoded in the UI with icons/tooltips/order, and are
# defaults only at the TOP level of this directory. Everything else under
# RISER_STL_DIR -- at any depth -- is a library item returned by
# /api/riser-pad/library.
# To add a library item: drop <Name>.stl anywhere under assets/riser-pad-stls/
# and push. A whole contributed batch goes in its own folder, and that folder's
# name carries the credit for all of it -- see Template attribution below.
DEFAULT_STYLE     = 'Solid'
DEFAULT_STL_NAMES = {'Solid', 'Skeleton', 'Drop-thru'}


# -- Usage logging webhook ----------------------------------------------------
# Apps Script web-app URL that receives preview/download events and appends
# them to a Google Sheet. Set in the Render dashboard env vars (NOT in git) --
# see download_log_setup.md at the project root for the one-time setup. If
# unset, /api/log-event is a no-op (returns 204 without forwarding). Local dev
# without the env var works the same way: events are silently dropped.
LOG_WEBHOOK_URL = os.environ.get('LOG_WEBHOOK_URL', '').strip()


# 'style' arrives from the client and, since library ids now carry a
# contributor-folder segment ("Nikita Che [...]/Arsenal"), legitimately contains
# '/'. So the join is resolved and checked to land inside RISER_STL_DIR rather
# than trusted -- without this, a crafted style walks the filesystem for any
# readable *.stl. Backslash is normalised first because a Windows-style
# separator is not a separator to posixpath and would slip past the check.
def get_master_path(style):
    if not isinstance(style, str) or not style:
        raise FileNotFoundError("Master STL not found: empty style")

    root = os.path.realpath(RISER_STL_DIR)
    path = os.path.realpath(os.path.join(root, style.replace('\\', '/') + '.stl'))

    # commonpath, not startswith: 'riser-pad-stls-evil' has the root as a string
    # prefix but is not inside it.
    if path != root and os.path.commonpath([root, path]) != root:
        raise FileNotFoundError(f"Master STL not found: '{style}.stl'")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Master STL not found: '{style}.stl'")
    return path


# -- Master geometry cache -----------------------------------------------------
# The client needs each master's real X extent to clamp its sliders (it used to
# carry a mirrored PAD_HALF_LEN = 39.0, which is wrong for 26 of the current
# templates). Parsing all 40 masters costs ~0.3 s, so it is done once and cached
# rather than per request. Keyed on mtime+size so dropping in a replacement
# master during local dev is picked up without a restart.
_METRICS_CACHE = {}


def master_metrics_cached(path):
    st  = os.stat(path)
    key = (st.st_mtime_ns, st.st_size)
    hit = _METRICS_CACHE.get(path)
    if hit and hit[0] == key:
        return hit[1]
    metrics = rp.master_metrics(path)
    _METRICS_CACHE[path] = (key, metrics)
    return metrics


# -- Template attribution ------------------------------------------------------
# Outside-contributed masters carry their credit in the filename itself, so
# adding a credited template stays a single admin action (drop or rename a file)
# and no registry or per-contributor code exists:
#
#   Solid.stl                                                           -> house template, no credit
#   Skoa Vapor 26 [Template by Nikita Che].stl                          -> credit
#   Skoa Vapor 26 [Template by Nikita Che] [printables.com+@Shade].stl  -> credit + URL
#
# Bracket contents are printed VERBATIM. There is deliberately no credit
# vocabulary in this file -- "Template by X" is a house habit, not a rule, so the
# scheme does not over-fit any one contributor's workflow. Field 1 is the credit
# line, field 2 the URL line; both optional, any extras ignored.
#
# '/' is illegal in a filename, so a URL is written with '+' and swapped back for
# display. Nothing resolves it: it is plain text on the page by design, and that
# choice is what keeps a platform-shorthand -> URL map out of this file. See
# Design Documents/RISER_PAD_GENERATOR.md, Template attribution.
#
# NOTE: '[' is a glob metacharacter, and it now appears in DIRECTORY names too.
# Only os.walk / os.listdir traverse RISER_STL_DIR today; a glob.glob or
# pathlib.Path.glob over this tree would silently misread these names and skip
# an entire contributor's batch.

_BRACKET_FIELD_RE = re.compile(r'\[([^\[\]]*)\]')


def parse_style_stem(stem):
    """Split a master STL filename stem into display name + attribution.

    Returns {'id', 'name', 'credit', 'link'}. 'id' is the RAW stem and stays the
    wire identifier the client sends back as 'style', so get_master_path() and
    DEFAULT_STL_NAMES matching are both unaffected by this parsing.
    """
    # Positional, NOT compacted: an empty bracket is a deliberate placeholder,
    # so 'Name [] [url]' keeps the URL in the URL slot instead of silently
    # promoting it into the credit line (and skipping the '+' -> '/' swap).
    fields = [m.group(1).strip() for m in _BRACKET_FIELD_RE.finditer(stem)]

    first = _BRACKET_FIELD_RE.search(stem)
    name  = (stem[:first.start()] if first else stem).strip()
    if not name:                       # pathological "[only a bracket]" stem
        name = stem.strip()

    return {
        'id':     stem,
        'name':   name,
        'credit': fields[0] if len(fields) > 0 else '',
        'link':   fields[1].replace('+', '/') if len(fields) > 1 else '',
    }


# A contributor's whole batch is credited by ONE rename -- of the folder, not of
# every file in it:
#
#   riser-pad-stls/
#     Nikita Che [Template by Nikita Che] [printables.com+@Shade]/
#       Arsenal.stl        -> credited to Nikita Che
#       Atlas.stl          -> credited to Nikita Che
#
# Same grammar, same parser, one level up: the folder's leading text is a label
# for the operator's benefit and is ignored, and its bracket fields become the
# default credit/link for every master beneath it. A file that carries its own
# brackets overrides them field by field. Nesting deeper is supported -- the
# nearest ancestor with a non-empty field wins -- so a folder-per-batch under a
# folder-per-contributor works without any change here.
#
# Display names are untouched by this: a folder-credited template keeps a short
# stem, which is the point. Per-file bracketing still works and is the right
# tool for a one-off contribution.
def parse_folder_attribution(rel_dir):
    """Fold a relative directory path into inherited {'credit', 'link'}.

    Walks root -> leaf so a deeper folder overrides a shallower one, and only
    non-empty fields override, so an intermediate folder with no brackets is
    transparent rather than credit-erasing.
    """
    credit = link = ''
    if not rel_dir:
        return {'credit': credit, 'link': link}
    for segment in rel_dir.split('/'):
        parsed = parse_style_stem(segment)
        credit = parsed['credit'] or credit
        link   = parsed['link']   or link
    return {'credit': credit, 'link': link}


# -- Flask app ----------------------------------------------------------------
app = Flask(__name__, static_folder=None)


# -- Warmup / health ----------------------------------------------------------
# Cold-start absorber. Render's free tier spins down after 15 min idle; the
# next request triggers a ~30s wake-up. Tool pages on Netlify fire a
# fire-and-forget fetch to this endpoint on DOMContentLoaded (LT.pingApi in
# shared.js) so Render starts warming up the moment a visitor lands. By the
# time they hit Preview the cold-start delay is mostly absorbed by their
# reading time. Returns a tiny string so the response is cheap; no CORS
# headers needed because the page-side fetch uses `mode: 'no-cors'`.

@app.route('/api/health')
def health():
    return 'ok', 200


# -- Usage logging ------------------------------------------------------------
# Receives fire-and-forget JSON events from the page (LT.logEvent in
# shared.js) and forwards to the Apps Script webhook. We enrich with Referer
# + User-Agent server-side so the page payload stays small. The endpoint
# returns 204 unconditionally -- even if the webhook is unset or the upstream
# call fails -- because the page doesn't read the response, and we never want
# logging plumbing to surface as a user-visible error.
#
# Payload shapes (the page guarantees these):
#   preview:  {type: 'preview',  tool, session_id}
#   download: {type: 'download', tool, session_id, unit, params: {...}}

@app.route('/api/log-event', methods=['POST'])
def api_log_event():
    if not LOG_WEBHOOK_URL:
        return '', 204  # logger not wired -- silently drop
    try:
        payload = request.get_json(force=True, silent=True) or {}
        payload['referrer']   = request.headers.get('Referer', '')
        payload['user_agent'] = request.headers.get('User-Agent', '')
        requests.post(LOG_WEBHOOK_URL, json=payload, timeout=2)
    except Exception:
        # Never let a webhook hiccup propagate. The download/preview the user
        # actually cares about already succeeded by the time we get here.
        pass
    return '', 204


# -- Pivot cup API ------------------------------------------------------------

@app.route('/api/pivot-cup/generate', methods=['POST'])
def api_pivot_cup_generate():
    try:
        data = request.get_json(force=True)
        mode = str(data.get('mode', 'pointed')).lower()
        pd   = float(data.get('pivot_d',      0))
        pl   = float(data.get('pivot_l',      0))
        sd   = float(data.get('socket_d',     0))
        sdep = float(data.get('socket_depth', 0))

        pivot_cup.validate(mode, pd, pl, sd, sdep)
        stl_bytes = pivot_cup.build_stl(mode, pd, pl, sd, sdep)
        filename  = pivot_cup.filename_for(mode, pd, pl, sd, sdep)

        return send_file(
            io.BytesIO(stl_bytes),
            mimetype='application/octet-stream',
            as_attachment=False,
            download_name=filename,
        )

    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        app.logger.exception("Pivot cup generation error")
        return jsonify({'error': f'Generation failed: {e}'}), 500


# -- Riser pad API ------------------------------------------------------------

@app.route('/api/riser-pad/library', methods=['GET'])
def api_riser_pad_library():
    """Return every master STL, including the three top-level defaults.

    Shape: [{id, name, credit, link, default, x_min, x_max, height}, ...].
    Defaults carry default=True and are filtered out of the drawer by the
    client, which still needs their geometry to clamp its sliders. Walks
    subdirectories, so contributed batches can live in their own folder; 'id'
    becomes '<rel-dir>/<stem>' and stays the wire identifier the client sends
    back as 'style'. Credit/link fall back to the folder's own bracket fields
    (parse_folder_attribution) when the file carries none. Sorted by display
    name, not by id, so neither a credit nor a folder can reorder the list.
    """
    items = []
    if os.path.isdir(RISER_STL_DIR):
        for dirpath, dirnames, filenames in os.walk(RISER_STL_DIR):
            dirnames.sort()
            rel_dir = os.path.relpath(dirpath, RISER_STL_DIR)
            rel_dir = '' if rel_dir == '.' else rel_dir.replace(os.sep, '/')
            folder = parse_folder_attribution(rel_dir)
            for fname in sorted(filenames):
                if not fname.endswith('.stl'):
                    continue
                stem = fname[:-4]
                item = parse_style_stem(stem)
                # The three defaults are only defaults at the top level; a
                # contributor may legitimately ship their own 'Solid'. They are
                # RETURNED rather than skipped, because the client needs their
                # geometry too -- it filters them out of the drawer by this flag.
                item['default'] = (not rel_dir and stem in DEFAULT_STL_NAMES)
                item['id'] = f'{rel_dir}/{stem}' if rel_dir else stem
                # File-level brackets win; the folder only fills what's blank,
                # so one contributed template can carry its own credit inside
                # someone else's folder.
                item['credit'] = item['credit'] or folder['credit']
                item['link']   = item['link']   or folder['link']
                try:
                    m = master_metrics_cached(os.path.join(dirpath, fname))
                    item['x_min']  = round(m['x_min'], 3)
                    item['x_max']  = round(m['x_max'], 3)
                    item['height'] = round(m['height'], 3)
                except Exception:
                    # An unreadable master must not take down the whole listing;
                    # the client falls back to a safe range when these are absent.
                    app.logger.exception("Could not read metrics for %s", fname)
                items.append(item)
    items.sort(key=lambda it: it['name'].lower())
    return jsonify(items)


@app.route('/api/riser-pad/slice', methods=['POST'])
def api_riser_pad_slice():
    data          = request.get_json()
    style         = data.get('style', DEFAULT_STYLE)
    center_height = float(data.get('center_height', 5.0))
    angle_deg     = float(data.get('angle', 0.0))

    try:
        master_path   = get_master_path(style)
        metrics       = master_metrics_cached(master_path)
        rp.validate(center_height, angle_deg, metrics)
    except (FileNotFoundError, ValueError) as e:
        return jsonify({'error': str(e)}), 400

    try:
        manifold  = rp.slice_master(master_path, center_height, angle_deg)
        stl_bytes = rp.to_stl_bytes(manifold)
    except Exception as e:
        app.logger.exception("Riser pad slice error")
        return jsonify({'error': f'Slice failed: {e}'}), 500

    # Display name, not the raw stem: attribution is site-time only and must
    # never leak into a download filename (design doc, Template attribution).
    # basename first: 'style' may carry a contributor-folder segment, and that
    # folder's own bracket fields would otherwise be read as this template's.
    stem     = style.replace('\\', '/').rsplit('/', 1)[-1]
    filename = rp.filename_for(parse_style_stem(stem)['name'], center_height, angle_deg)
    return send_file(io.BytesIO(stl_bytes),
                     mimetype='application/octet-stream',
                     as_attachment=False,
                     download_name=filename)


# -- Glossary sub-app ---------------------------------------------------------
# Mount the glossary Flask app at /glossary so Netlify-Tools can proxy
# /glossary* here via _redirects (same pattern as /api/*).
#
# DispatcherMiddleware sets SCRIPT_NAME=/glossary before forwarding to the
# glossary sub-app, which makes url_for() inside the glossary templates
# automatically produce /glossary/... paths — no template edits needed.
#
# IMPORTANT: gunicorn must run `site_app:application`, not `site_app:app`.
# The health check at /api/health still works because unmatched paths fall
# through to the default `app`.

from werkzeug.middleware.dispatcher import DispatcherMiddleware
import glossary_app as _glossary_module

application = DispatcherMiddleware(app, {
    '/glossary': _glossary_module.app,
})


# -- Boot ---------------------------------------------------------------------

if __name__ == '__main__':
    # ===== LOCAL DEV ONLY =====================================================
    # Production gunicorn imports this module and never reaches __main__, so
    # everything below ships nowhere -- it exists purely so `python site_app.py`
    # (or Run Flask.bat) can serve the full site at localhost:5000 without
    # standing up a separate static server. Static surfaces are read from
    # ../Tools/ (the canonical static source -- the same directory Netlify
    # builds from in production), keeping a single source of truth.

    LOCAL_TOOLS_DIR = os.path.normpath(os.path.join(BASE_DIR, '..', 'Tools'))

    @app.route('/')
    def _local_root():
        return send_from_directory(LOCAL_TOOLS_DIR, 'index.html')

    @app.route('/shared.css')
    def _local_shared_css():
        return send_from_directory(LOCAL_TOOLS_DIR, 'shared.css')

    @app.route('/shared.js')
    def _local_shared_js():
        return send_from_directory(LOCAL_TOOLS_DIR, 'shared.js')

    @app.route('/pivot-cup/')
    @app.route('/pivot-cup/index.html')
    def _local_pivot_cup_page():
        return send_from_directory(os.path.join(LOCAL_TOOLS_DIR, 'pivot-cup'),
                                   'index.html')

    @app.route('/riser-pad/')
    @app.route('/riser-pad/index.html')
    def _local_riser_pad_page():
        return send_from_directory(os.path.join(LOCAL_TOOLS_DIR, 'riser-pad'),
                                   'index.html')

    print()
    print('  Longboard Technology - Local Dev Server')
    print(f'  Static surfaces from: {LOCAL_TOOLS_DIR}')
    print('  Tools:  /pivot-cup/   /riser-pad/')
    print()
    print('  http://localhost:5000')
    print()
    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
