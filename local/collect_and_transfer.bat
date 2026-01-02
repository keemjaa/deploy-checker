@echo off
setlocal enabledelayedexpansion
chcp 65001 > nul

REM ============================================================
REM Git情報収集 & EC2転送スクリプト
REM 
REM 使用方法:
REM   collect_and_transfer.bat C:\repos ec2-user@your-ec2-ip
REM ============================================================

if "%~1"=="" (
    echo 使用方法: %~nx0 ^<repos_directory^> ^<ec2_user@host^> [remote_path]
    echo.
    echo 例: %~nx0 C:\projects\java-apps ec2-user@10.0.0.100
    echo 例: %~nx0 C:\projects\java-apps ec2-user@10.0.0.100 /home/ec2-user/deploy-checker/config
    exit /b 1
)

set "REPOS_DIR=%~1"
set "EC2_HOST=%~2"
set "REMOTE_PATH=%~3"

if "%REMOTE_PATH%"=="" set "REMOTE_PATH=/home/ec2-user/deploy-checker/config"

set "SCRIPT_DIR=%~dp0"
set "TEMP_FILE=%TEMP%\git_info_%RANDOM%.yaml"

echo ============================================================
echo Git情報収集 ^& EC2転送
echo ============================================================
echo.

REM Step 1: Git情報を収集
echo [1/2] Git情報を収集中...
call "%SCRIPT_DIR%collect_git_info.bat" "%REPOS_DIR%" > "%TEMP_FILE%"

if not exist "%TEMP_FILE%" (
    echo [ERROR] Git情報の収集に失敗しました
    exit /b 1
)

echo      完了: %TEMP_FILE%
echo.

REM Step 2: EC2に転送
echo [2/2] EC2に転送中...
echo      転送先: %EC2_HOST%:%REMOTE_PATH%/git_info.yaml

scp "%TEMP_FILE%" "%EC2_HOST%:%REMOTE_PATH%/git_info.yaml"

if errorlevel 1 (
    echo [ERROR] ファイル転送に失敗しました
    echo.
    echo 以下を確認してください:
    echo   - SSH接続が可能か
    echo   - SSHキーが設定されているか
    echo   - リモートパスが存在するか
    echo.
    echo 手動でコピーする場合:
    echo   scp "%TEMP_FILE%" %EC2_HOST%:%REMOTE_PATH%/git_info.yaml
    del "%TEMP_FILE%" 2>nul
    exit /b 1
)

echo      完了
echo.

REM 一時ファイル削除
del "%TEMP_FILE%" 2>nul

echo ============================================================
echo 転送完了
echo ============================================================
echo.
echo EC2で以下のコマンドを実行してチェックを開始できます:
echo   cd %REMOTE_PATH:\=/%/..
echo   python ec2/deploy_checker.py --resources config/resources.yaml --git-info config/git_info.yaml
echo.

exit /b 0
