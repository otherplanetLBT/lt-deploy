@echo off
cd /d "%~dp0"

REM Conversation-driven push. Update the commit message each run to match what
REM this session is shipping; the comment below records the intended changeset.
REM (For ad-hoc solo pushes outside a conversation, use Manual push.bat.)
REM
REM Shipping this run -- AT Mini Test Fleet, tranche 15:
REM
REM   1. Testfleet/wheels/: 9 wheel photos (JPG, 600 px) for the Tally
REM      application and checkout forms, which show the picked wheel's
REM      photo. Nothing else changes; nothing outside Testfleet/.
REM
REM Verification: git status --short in deploy/ listed only Testfleet/wheels/
REM      before this run; sha256 of the 9 files equals the source copies.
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
git commit -m "Testfleet: add wheel photos for the application forms"
git push origin main

pause
