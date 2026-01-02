@echo off
setlocal enabledelayedexpansion
chcp 65001 > nul

REM ============================================================
REM AWS デプロイチェックツール - ローカルPC用ランチャー (Windows)
REM ============================================================

set "SCRIPT_DIR=%~dp0"

if "%~1"=="" goto :show_menu

REM コマンドライン引数がある場合
set "COMMAND=%~1"
shift

if /i "%COMMAND%"=="collect" goto :cmd_collect
if /i "%COMMAND%"=="config" goto :cmd_config
if /i "%COMMAND%"=="transfer" goto :cmd_transfer
if /i "%COMMAND%"=="help" goto :show_help

echo [ERROR] 不明なコマンド: %COMMAND%
goto :show_help

REM ============================================================
REM メニュー表示
REM ============================================================
:show_menu
cls
echo ============================================================
echo   AWS デプロイチェックツール - ローカルPC用
echo ============================================================
echo.
echo   1. Git情報を収集 (collect)
echo   2. チェック設定ファイルを作成 (config)
echo   3. Git情報をEC2に転送 (transfer)
echo   4. ヘルプを表示
echo   5. 終了
echo.
echo ============================================================
echo.
set /p CHOICE="選択してください (1-5): "

if "%CHOICE%"=="1" goto :menu_collect
if "%CHOICE%"=="2" goto :menu_config
if "%CHOICE%"=="3" goto :menu_transfer
if "%CHOICE%"=="4" goto :show_help
if "%CHOICE%"=="5" exit /b 0

echo.
echo [ERROR] 無効な選択です
pause
goto :show_menu

REM ============================================================
REM コマンド実行
REM ============================================================
:menu_collect
echo.
set /p REPOS_DIR="リポジトリのディレクトリパスを入力: "
set /p OUTPUT_FILE="出力ファイル名 (デフォルト: git_info.yaml): "
if "%OUTPUT_FILE%"=="" set "OUTPUT_FILE=git_info.yaml"

call "%SCRIPT_DIR%local\collect_git_info.bat" "%REPOS_DIR%" > "%OUTPUT_FILE%"
echo.
echo Git情報を保存しました: %OUTPUT_FILE%
pause
goto :show_menu

:cmd_collect
if "%~1"=="" (
    echo 使用方法: %~nx0 collect ^<repos_directory^> [output_file]
    exit /b 1
)
set "REPOS_DIR=%~1"
set "OUTPUT_FILE=%~2"
if "%OUTPUT_FILE%"=="" set "OUTPUT_FILE=git_info.yaml"

call "%SCRIPT_DIR%local\collect_git_info.bat" "%REPOS_DIR%" > "%OUTPUT_FILE%"
echo Git情報を保存しました: %OUTPUT_FILE%
exit /b 0

:menu_config
echo.
python "%SCRIPT_DIR%local\generate_config.py"
pause
goto :show_menu

:cmd_config
python "%SCRIPT_DIR%local\generate_config.py" %1 %2 %3 %4
exit /b %ERRORLEVEL%

:menu_transfer
echo.
set /p REPOS_DIR="リポジトリのディレクトリパスを入力: "
set /p EC2_HOST="EC2ホスト (例: ec2-user@10.0.0.100): "
set /p REMOTE_PATH="リモートパス (デフォルト: /home/ec2-user/deploy-checker/config): "

if "%REMOTE_PATH%"=="" set "REMOTE_PATH=/home/ec2-user/deploy-checker/config"

call "%SCRIPT_DIR%local\collect_and_transfer.bat" "%REPOS_DIR%" "%EC2_HOST%" "%REMOTE_PATH%"
pause
goto :show_menu

:cmd_transfer
if "%~1"=="" (
    echo 使用方法: %~nx0 transfer ^<repos_directory^> ^<ec2_user@host^> [remote_path]
    exit /b 1
)
call "%SCRIPT_DIR%local\collect_and_transfer.bat" %1 %2 %3
exit /b %ERRORLEVEL%

REM ============================================================
REM ヘルプ表示
REM ============================================================
:show_help
echo.
echo ============================================================
echo AWS デプロイチェックツール - ローカルPC用
echo ============================================================
echo.
echo 使用方法:
echo   %~nx0                      - 対話形式メニューを表示
echo   %~nx0 ^<command^> [options]  - コマンドを直接実行
echo.
echo コマンド:
echo   collect ^<repos_dir^> [output_file]
echo       Gitリポジトリの情報を収集してYAMLファイルに出力
echo.
echo   config
echo       チェック設定ファイルを対話形式で作成
echo.
echo   transfer ^<repos_dir^> ^<ec2_host^> [remote_path]
echo       Git情報を収集してEC2に転送
echo.
echo 使用例:
echo   %~nx0 collect C:\projects\java-apps
echo   %~nx0 collect C:\projects\java-apps git_info.yaml
echo   %~nx0 config
echo   %~nx0 transfer C:\projects ec2-user@10.0.0.100
echo.
echo ワークフロー:
echo   1. ローカルPCでGit情報を収集
echo      %~nx0 collect C:\projects git_info.yaml
echo.
echo   2. EC2にファイルを転送
echo      scp git_info.yaml ec2-user@your-ec2:/path/to/config/
echo      または
echo      %~nx0 transfer C:\projects ec2-user@your-ec2
echo.
echo   3. EC2でチェックを実行
echo      python deploy_checker.py --resources resources.yaml --git-info git_info.yaml
echo.
if "%~1"=="" pause
if "%~1"=="" goto :show_menu
exit /b 0
