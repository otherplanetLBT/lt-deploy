@echo off
cd /d "%~dp0"

REM Conversation-driven push. Update the commit message each run to match what
REM this session is shipping; the comment below records the intended changeset.
REM (For ad-hoc solo pushes outside a conversation, use Manual push.bat.)
REM
REM Shipping this run -- AT Mini Test Fleet, tranche 15:
REM
REM   1. Testfleet/index.html: landing page rewritten to Program/LANDING.md
REM      draft 3 (approved 2026-12-14). Same head, nav, CSS and JS.
REM   2. Testfleet/portal/index.html: footer line now shows the email
REM      address (mailto). Nothing outside Testfleet/.
REM
REM Verification: git status --short in deploy/ listed only these two files;
REM      landing text 21/21 items found in LANDING.md; render check clean.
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
git commit -m "Testfleet: landing page draft 3, portal footer email"
git push origin main

pause
