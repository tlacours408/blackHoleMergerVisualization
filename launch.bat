@echo off
rem Starts the GUI from this folder's .venv; pythonw opens no console window
cd /d "%~dp0"
rem First run on a new machine: setup.bat installs Python 3.14 if needed, the packages and a desktop icon
if not exist ".venv\Scripts\pythonw.exe" (
	echo First run: setting up. This downloads about 1 GB and takes a few minutes.
	call setup.bat
	if errorlevel 1 exit /b 1
)
if not exist ".venv\Scripts\pythonw.exe" (
	echo FAILURE: .venv not found in %~dp0 after setup; see README.md, Setup.
	pause
	exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" src\main.py %*
