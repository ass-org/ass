@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
set "GIT_BASH="
if exist "%ProgramFiles%\Git\bin\bash.exe" set "GIT_BASH=%ProgramFiles%\Git\bin\bash.exe"
if not defined GIT_BASH if exist "%ProgramFiles(x86)%\Git\bin\bash.exe" set "GIT_BASH=%ProgramFiles(x86)%\Git\bin\bash.exe"
if not defined GIT_BASH if exist "%LocalAppData%\Programs\Git\bin\bash.exe" set "GIT_BASH=%LocalAppData%\Programs\Git\bin\bash.exe"
if not defined GIT_BASH (
    for /f "delims=" %%I in ('where bash.exe 2^>nul') do (
        set "GIT_BASH=%%I"
        goto :found
    )
)
:found
if not defined GIT_BASH (
    echo [ass-shell] Git Bash ^(bash.exe^) not found. Please install Git for Windows.
    pause
    exit /b 1
)
"%GIT_BASH%" --login -i -c "exec '%SCRIPT_DIR:\=/%shell'"
