@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if not exist ".venv\Scripts\python.exe" goto failed
set "P=.venv\Scripts\python.exe"
"%P%" -m pip install -r requirements.txt || goto failed
"%P%" scripts\install_scene_models.py || goto failed
"%P%" scripts\install_portable.py || goto failed
"%P%" scripts\install_outdoors.py || goto failed
call start.bat --check || goto failed
echo Setup complete. Open start.bat to begin.
pause
exit /b 0
:failed
echo Setup incomplete. Check the error above. Rerun setup.bat to retry.
pause
exit /b 1
