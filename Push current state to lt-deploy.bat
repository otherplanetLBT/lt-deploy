@echo off
cd /d "%~dp0"

REM Conversation-driven push. Update the commit message each run to match what
REM this session is shipping; the comment below records the intended changeset.
REM (For ad-hoc solo pushes outside a conversation, use Manual push.bat.)
REM
REM Shipping this run -- AT Mini Test Fleet, build updates and review fix:
REM
REM   Testfleet/review/index.html: the applicant's name on each button,
REM   the confirmation message pinned in view, and a Build updates tab.
REM   Testfleet/portal/index.html, Testfleet/site.css: the Build updates
REM   panel, the same notes on every tester's page. Nothing else.
REM
REM Verification: rendered at 1280 and 390 px against fake services,
REM      30 and 28 checks (review), 32 (portal), no page errors.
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
git commit -m "Testfleet: build updates on the portal, written from the review page"
git push origin main

pause
