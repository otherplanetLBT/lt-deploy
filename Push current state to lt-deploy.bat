@echo off
cd /d "%~dp0"

REM Conversation-driven push. Update the commit message each run to match what
REM this session is shipping; the comment below records the intended changeset.
REM (For ad-hoc solo pushes outside a conversation, use Manual push.bat.)
REM
REM Shipping this run -- AT Mini Test Fleet, review page sign-in:
REM
REM   Testfleet/review/index.html: stays signed in for 30 days on a
REM   browser after one Google sign-in; a Sign out button. Nothing else.
REM
REM Verification: rendered at 1280 and 390 px against fake services,
REM      26 checks, no page errors.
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
git commit -m "Testfleet: review page stays signed in"
git push origin main

pause
