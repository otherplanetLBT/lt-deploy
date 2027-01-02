@echo off
cd /d "%~dp0"

REM Conversation-driven push. Update the commit message each run to match what
REM this session is shipping; the comment below records the intended changeset.
REM (For ad-hoc solo pushes outside a conversation, use Manual push.bat.)
REM
REM Shipping this run -- AT Mini Test Fleet, emails sent from the review page:
REM
REM   Testfleet/review: write and send emails, sign-in by emailed link.
REM   Testfleet/portal: no Drive links.
REM   Testfleet home and apply: link preview (share.jpg). Footers say 2027.
REM   Nothing else. The main site (Landing) is NOT in this push.
REM
REM   The new Code.gs is already deployed (version 27).
REM
REM Verification: rendered at 1280 and 390 px on the real script,
REM      42 checks, no page errors.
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
git commit -m "Testfleet: emails from the review page, no Drive links, link preview"
git push origin main

pause
