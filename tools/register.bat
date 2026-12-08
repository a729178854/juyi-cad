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
  echo Build the solution first: msbuild src\JuyiSheetMetal.sln /p:Configuration=Release /p:Platform=x64
  exit /b 1
)

echo Registering JuyiSheetMetal add-in...
echo Target: %DLL%
"%REGASM%" /codebase "%DLL%"

if errorlevel 1 (
  echo.
  echo [FAILED] Run this script as Administrator.
  exit /b 1
)

echo.
echo [OK] Registered. Start SolidWorks then enable it in Tools ^-^> Add-Ins.
endlocal
