@echo off
cd /d "%~dp0"

REM Conversation-driven push. Update the commit message each run to match what
REM this session is shipping; the comment below records the intended changeset.
REM (For ad-hoc solo pushes outside a conversation, use Manual push.bat.)
REM
REM Shipping this run -- AT Mini Test Fleet, tranche 20 (terms and waiver live):
REM
REM   Testfleet/terms/index.html (new): terms T1 and waiver W1 in full.
REM   Testfleet/portal/waiver/index.html: printable signed waiver, W1 text.
REM   Testfleet/index.html: prototype warning line, return shipping in the
REM   original box, buyback price wording. Testfleet/apply/index.html: "Read the terms first?" link.
REM   Testfleet/site.css: three .legal rules. Nothing else.
REM
REM Verification: AT Mini Test Fleet's Audit/render_legal.py --check OK for
REM      both pages; rendered at 1280 and 390 px with no page errors.
REM ---------------------------------------------------------------------------
REM Standing note (not per-session): the automatic glossary.db copy step was
REM removed 2026-08-28 by operator decision -- the glossary DB doesn't change
REM often enough to justify re-copying it on every push, so the committed
REM Render/glossary.db stays whatever was last checked in until refreshed on
REM purpose. To refresh it manually before a push, run from deploy\:
REM   copy /Y "..\..\The Ultimate Longboard Wiki Project\Wiki\Glossary\glossary.db" "Render\glossary.db"
REM ---------------------------------------------------------------------------

git add -A
git status
git commit -m "Testfleet: terms page (T1), printable waiver (W1), landing lines"
git push origin main

pause
