@echo off
rem One-time setup on a render machine: Python 3.14, the .venv, the pip packages and the GPU check.
rem Safe to run again: an existing .venv is kept and only updated from requirements.txt.
setlocal
cd /d "%~dp0"
set "pythonVersion=3.14"
set "pythonPackage=Python.Python.3.14"
set "pythonExe="
set "result=1"

call :findPython
if not defined pythonExe (
	echo Python %pythonVersion% not found. Installing it with winget; Windows may ask for permission...
	winget install --id %pythonPackage% --exact --silent --accept-package-agreements --accept-source-agreements
	call :findPython
)
if not defined pythonExe (
	echo FAILURE: Python %pythonVersion% is not installed and winget could not install it.
	echo Install it from https://www.python.org/downloads/ and run setup.bat again.
	goto finish
)
echo Python: %pythonExe%

if exist ".venv\Scripts\python.exe" (
	rem A .venv from another Python version, or from an install without its own standard library, would install mismatched packages
	".venv\Scripts\python.exe" -c "import os, sys; sys.exit(0 if sys.version_info[:2] == (3, 14) and os.path.isfile(os.path.join(sys.base_prefix, 'Lib', 'os.py')) else 1)" 2>nul
	if errorlevel 1 (
		echo FAILURE: .venv was made with another Python version or an incomplete Python install. Delete the .venv folder and run setup.bat again.
		goto finish
	)
	echo Reusing .venv
) else (
	echo Creating .venv...
	"%pythonExe%" -m venv .venv
	if errorlevel 1 (
		echo FAILURE: could not create .venv
		goto finish
	)
)

echo Installing packages from requirements.txt; the first run downloads about 1 GB...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --upgrade pip
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
	echo FAILURE: pip could not install requirements.txt
	goto finish
)

echo Checking the GPU...
".venv\Scripts\python.exe" src\gpuCheck.py
if errorlevel 1 (
	echo FAILURE: setup finished but the GPU check failed; see README.md, Render machines.
	goto finish
)
rem A desktop icon so the app starts with a double-click from now on
echo Adding the Black Hole Merger desktop shortcut...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$link = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop') + '\Black Hole Merger.lnk'); $link.TargetPath = '%~dp0launch.bat'; $link.WorkingDirectory = '%~dp0'; $link.IconLocation = '%~dp0icon.ico,0'; $link.WindowStyle = 7; $link.Save()"
if errorlevel 1 echo Could not add the desktop shortcut; start the app with launch.bat instead.
echo SUCCESS: setup complete. Double-click the Black Hole Merger desktop icon or launch.bat to start the app.
set "result=0"

:finish
pause
exit /b %result%

:findPython
rem The py launcher finds any registered 3.14; a fresh per-user winget install may not be on PATH yet
set "launcherPython="
for /f "delims=" %%p in ('py -%pythonVersion% -c "import sys; print(sys.executable)" 2^>nul') do set "launcherPython=%%p"
rem Only an install with its own standard library (Lib\os.py beside python.exe) can make a working .venv
for %%p in ("%launcherPython%" "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" "%ProgramFiles%\Python314\python.exe" "C:\Python314\python.exe") do (
	if not defined pythonExe if exist "%%~dpp\Lib\os.py" if exist "%%~p" set "pythonExe=%%~p"
)
exit /b
