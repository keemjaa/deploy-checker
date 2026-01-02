@echo off
setlocal enabledelayedexpansion
chcp 65001 > nul

REM ============================================================
REM Git情報収集スクリプト (Windows版)
REM 複数のGitリポジトリからバージョン情報を収集してYAML形式で出力
REM
REM 使用方法:
REM   collect_git_info.bat C:\repos\repo1 C:\repos\repo2
REM   collect_git_info.bat C:\repos > git_info.yaml
REM ============================================================

if "%~1"=="" (
    echo 使用方法: %~nx0 ^<repo_path^> [repo_path2] ...
    echo   または: %~nx0 ^<directory_containing_repos^>
    exit /b 1
)

REM ヘッダー出力
echo # Git Repository Information
echo # Generated: %DATE% %TIME%
echo # Host: %COMPUTERNAME%
echo.
echo repositories:

REM 引数を処理
:process_args
if "%~1"=="" goto :end

set "TARGET_PATH=%~1"

REM Gitリポジトリかチェック
if exist "%TARGET_PATH%\.git" (
    call :get_git_info "%TARGET_PATH%"
) else if exist "%TARGET_PATH%" (
    REM ディレクトリ内のリポジトリを検索
    for /d %%D in ("%TARGET_PATH%\*") do (
        if exist "%%D\.git" (
            call :get_git_info "%%D"
        )
    )
) else (
    echo [ERROR] Path not found: %TARGET_PATH% 1>&2
)

shift
goto :process_args

:end
exit /b 0

REM ============================================================
REM Gitリポジトリの情報を取得するサブルーチン
REM ============================================================
:get_git_info
set "REPO_PATH=%~1"
set "REPO_NAME=%~nx1"

pushd "%REPO_PATH%" 2>nul || exit /b 1

echo [INFO] Processing repository: %REPO_PATH% 1>&2

REM Git情報を取得
for /f "tokens=*" %%a in ('git rev-parse --abbrev-ref HEAD 2^>nul') do set "CURRENT_BRANCH=%%a"
for /f "tokens=*" %%a in ('git rev-parse HEAD 2^>nul') do set "COMMIT_HASH=%%a"
for /f "tokens=*" %%a in ('git rev-parse --short HEAD 2^>nul') do set "COMMIT_SHORT=%%a"
for /f "tokens=*" %%a in ('git log -1 --format^=%%ci 2^>nul') do set "COMMIT_DATE=%%a"
for /f "tokens=*" %%a in ('git log -1 --format^=%%s 2^>nul') do set "COMMIT_MESSAGE=%%a"

REM タグを取得
set "TAGS="
for /f "tokens=*" %%a in ('git tag --points-at HEAD 2^>nul') do (
    if "!TAGS!"=="" (
        set "TAGS=%%a"
    ) else (
        set "TAGS=!TAGS!,%%a"
    )
)

REM 未コミットの変更があるか
set "HAS_CHANGES=false"
git diff-index --quiet HEAD -- 2>nul || set "HAS_CHANGES=true"

REM YAML出力
echo   %REPO_NAME%:
echo     path: "%REPO_PATH%"
echo     branch: "%CURRENT_BRANCH%"
echo     commit_hash: "%COMMIT_HASH%"
echo     commit_short: "%COMMIT_SHORT%"
echo     commit_date: "%COMMIT_DATE%"
echo     commit_message: "%COMMIT_MESSAGE%"
echo     tags: "%TAGS%"
echo     has_uncommitted_changes: %HAS_CHANGES%
echo     jars:

REM JARファイルを検索
for /r %%F in (*.jar) do (
    set "JAR_PATH=%%F"
    set "JAR_PATH=!JAR_PATH:%REPO_PATH%\=!"
    
    REM ファイルサイズを取得
    for %%S in ("%%F") do set "JAR_SIZE=%%~zS"
    
    REM SHA256ハッシュを取得
    for /f "skip=1 tokens=*" %%H in ('certutil -hashfile "%%F" SHA256 2^>nul ^| findstr /v "hash"') do (
        set "JAR_HASH=%%H"
        set "JAR_HASH=!JAR_HASH: =!"
        goto :output_jar
    )
    :output_jar
    
    echo       - path: "!JAR_PATH!"
    echo         hash: "!JAR_HASH!"
    echo         size: !JAR_SIZE!
)

popd
exit /b 0
