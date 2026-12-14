@echo off
cd /d "%~dp0"

REM Conversation-driven push. Update the commit message each run to match what
REM this session is shipping; the comment below records the intended changeset.
REM (For ad-hoc solo pushes outside a conversation, use Manual push.bat.)
REM
REM Shipping this run -- AT Mini Test Fleet, tranche 14:
REM
REM   1. New static site folder Testfleet/ (the test-fleet pages, D-021/D-029):
REM      index.html (Test-fleet page), apply/index.html (Apply page, embeds
REM      Tally F1), portal/index.html (Tester portal, reads the Apps Script
REM      web app), plus site.css, site.js, favicons and apple-touch-icon.
REM      Self-contained styles (no dependency on Tools/shared.css).
REM      A third Netlify site from this repo: base directory Testfleet/, no
REM      build command. Nothing outside Testfleet/ is part of this push.
REM
REM Verification: git status --short in deploy/ listed only Testfleet/ before
REM this run; pages rendered and checked in tranche 12.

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
git commit -m "Add Testfleet/: test-fleet site (Test-fleet page, Apply page, Tester portal)"
git push origin main

pause
