@echo off
rem Windows: double-click this file. Opens the clichefix web page (paste a text, see the cliches). Nothing is uploaded.
rem Needs Python 3.11+; without it the ready-made clichefix.html next to this file is opened.
setlocal
set "ROOT=%~dp0"
set "APP=%USERPROFILE%\.clichefix-app"
set "OUT=%APP%\clichefix.html"
set "READY=%ROOT%clichefix.html"
if not exist "%APP%" mkdir "%APP%"

set "PY="
for %%C in ("py -3" "python" "python3") do (
  if not defined PY (
    %%~C -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
    if not errorlevel 1 set "PY=%%~C"
  )
)
if not defined PY (
  echo Python 3.11 or newer was not found ^(get it at https://www.python.org/downloads/^).
  goto :ready
)

%PY% -c "import yaml" >nul 2>&1
if errorlevel 1 (
  set "VPY=%APP%\venv\Scripts\python.exe"
  "%APP%\venv\Scripts\python.exe" -c "import yaml" >nul 2>&1
  if errorlevel 1 (
    echo First start: installing the one dependency ^(PyYAML^) into %APP%\venv ...
    %PY% -m venv "%APP%\venv" >nul 2>&1
    "%APP%\venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check PyYAML
    if errorlevel 1 (
      echo Could not install PyYAML ^(no internet?^).
      goto :ready
    )
  )
  set "PY="%APP%\venv\Scripts\python.exe""
)

set "PYTHONPATH=%ROOT%src"
%PY% -m clichefix export-web "%OUT%" >nul 2>&1
if errorlevel 1 (
  echo Could not build the page.
  goto :ready
)
echo Opening %OUT%
start "" "%OUT%"
goto :end

:ready
if exist "%READY%" (
  echo Opening the ready-made page instead.
  start "" "%READY%"
) else (
  pause
)
:end
endlocal
