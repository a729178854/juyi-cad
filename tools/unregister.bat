@echo off
chcp 65001 >nul
setlocal

set DLL=%~dp0..\src\JuyiSheetMetal.Addin\bin\x64\Release\JuyiSheetMetal.Addin.dll
set REGASM=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\RegAsm.exe

if not exist "%REGASM%" (
  echo [ERROR] RegAsm not found: %REGASM%
  exit /b 1
)

if not exist "%DLL%" (
  echo [ERROR] DLL not found: %DLL%
  exit /b 1
)

echo Unregistering JuyiSheetMetal add-in...
echo Make sure SolidWorks is closed before continuing.
pause

"%REGASM%" /unregister "%DLL%"

if errorlevel 1 (
  echo.
  echo [FAILED] Run this script as Administrator.
  exit /b 1
)

echo.
echo [OK] Unregistered.
endlocal
