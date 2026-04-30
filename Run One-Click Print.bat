@echo off
cd /d "%~dp0"
set "MENU_KEY=HKCU\Software\Classes\Directory\Background\shell\ONE-CLICK-PRINT-WRTS"
set "BAT_PATH=%~f0"

if /I "%~1"=="--install-context" goto :install_context
if /I "%~1"=="--uninstall-context" goto :uninstall_context
if /I "%~1"=="--run" (
    shift
    python "one_click_print_wrts.py" %*
    if errorlevel 1 pause
    goto :eof
)

REM Normal launch: direct run, drag/drop folder, or --pick.
python "one_click_print_wrts.py" %*
if errorlevel 1 pause
goto :eof

:install_context
reg add "%MENU_KEY%" /ve /d "ONE-CLICK-PRINT-WRTS" /f >nul
reg add "%MENU_KEY%" /v "Icon" /t REG_SZ /d "imageres.dll,-5324" /f >nul
reg add "%MENU_KEY%\command" /ve /d "cmd.exe /c \"\"%BAT_PATH%\" --run \"%%V\"\"" /f >nul
echo Installed context menu item: ONE-CLICK-PRINT-WRTS
echo Right-click folder background ^> Show more options ^> ONE-CLICK-PRINT-WRTS
pause
goto :eof

:uninstall_context
reg delete "%MENU_KEY%" /f >nul 2>&1
echo Removed context menu item: ONE-CLICK-PRINT-WRTS
pause
