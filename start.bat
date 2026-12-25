@echo off
rem BlendVoice one-command start (GUI bar + push-to-talk).
rem Works from any directory. Passing arguments to the app: start.bat --text "task"
setlocal
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%src;%PYTHONPATH%"
set "PYTHON=python"
if exist "%ROOT%.venv\Scripts\python.exe" set "PYTHON=%ROOT%.venv\Scripts\python.exe"
"%PYTHON%" -m blendvoice %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
  echo.
  echo Check the error above. Run start.bat --check for diagnostics.
  pause
)
endlocal & exit /b %RESULT%