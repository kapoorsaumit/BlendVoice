@echo off
rem BlendVoice one-command start (GUI bar + push-to-talk).
rem Works from any directory. Passing arguments to the app: start.bat --text "task"
setlocal
set "ROOT=%~dp0"
if not defined PYTHONPATH set "PYTHONPATH=%ROOT%src"
python -m blendvoice %*
if errorlevel 1 (
  echo.
  echo Dependencies may be missing. Install them with:
  echo   python -m pip install -r "%ROOT%requirements.txt"
  pause
)
endlocal