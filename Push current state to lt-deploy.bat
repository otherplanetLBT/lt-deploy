@echo off
cd /d "%~dp0"

REM Conversation-driven push. Update the commit message each run to match what
REM this session is shipping; the comment below records the intended changeset.
REM (For ad-hoc solo pushes outside a conversation, use Manual push.bat.)
REM
REM Shipping this run -- test fleet sign-ups open (D-097, LANDING):
REM
REM   Landing: Test Fleet link top right, Tools button font, footer 2027.
REM   Testfleet/terms: wheels held 2 weeks, folder-link line gone.
REM   Testfleet/review, portal: the same date; a loaner's note.
REM   Nothing else. Test data was wiped first.
REM
REM Verification: every page rendered at 1280 and 390 px, no page errors.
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
git commit -m "Main site links to the test fleet; board and wheels held the same 2 weeks"
git push origin main

pause
