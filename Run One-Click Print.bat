@echo off
cd /d "%~dp0"
REM Pass any arguments through: e.g. drag a folder onto this file, or:
REM   "Run One-Click Print.bat" "C:\path\to\folder"
REM   "Run One-Click Print.bat" --pick
python "one_click_print.py" %*
if errorlevel 1 pause
