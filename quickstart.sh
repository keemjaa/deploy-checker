#!/bin/bash
#
# クイックスタートスクリプト
# デプロイチェックツールのセットアップと簡易実行
#

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EC2_DIR="$SCRIPT_DIR/ec2"
CONFIG_DIR="$SCRIPT_DIR/config"

# 色付き出力
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

log_step() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

# 使用方法
usage() {
    cat << EOF
使用方法: $0 <command> [options]

コマンド:
  setup       - 依存関係のインストール
  discover    - AWSリソースを自動検出
  check       - デプロイチェックを実行
  quick       - 検出 + チェック (一括実行)

オプション:
  --config <file>     チェック設定ファイル
  --resources <file>  リソース定義ファイル
  --git-info <file>   Git情報ファイル
  --output <format>   出力形式 (console/json)
  --verbose           詳細出力

例:
  # セットアップ
  $0 setup

  # リソース自動検出
  $0 discover

  # チェック実行
  $0 check --resources config/resources.yaml --git-info config/git_info.yaml

  # 一括実行（検出 + チェック）
  $0 quick
EOF
    exit 1
}

# セットアップ
cmd_setup() {
    log_step "依存関係をインストールしています..."
    
    pip3 install --quiet boto3 pyyaml tabulate 2>/dev/null || {
        log_warn "pip3でのインストールに失敗。pip でリトライ..."
        pip install --quiet boto3 pyyaml tabulate
    }
    
    log_info "セットアップ完了"
    
    # AWS認証情報の確認
    log_step "AWS認証情報を確認中..."
    if aws sts get-caller-identity > /dev/null 2>&1; then
        ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
        log_info "AWS認証OK (Account: $ACCOUNT)"
    else
        log_error "AWS認証情報が設定されていません"
        log_info "aws configure を実行するか、IAMロールを設定してください"
        exit 1
    fi
}

# リソース検出
cmd_discover() {
    log_step "AWSリソースを検出中..."
    
    mkdir -p "$CONFIG_DIR"
    
    python3 "$EC2_DIR/discover_resources.py" \
        --output "$CONFIG_DIR/resources.yaml" \
        --verbose
    
    log_info "リソース設定を生成しました: $CONFIG_DIR/resources.yaml"
    log_warn "git_repo と jar_path の設定を手動で編集してください"
}

# チェック実行
cmd_check() {
    local resources_file="$CONFIG_DIR/resources.yaml"
    local config_file=""
    local git_info_file=""
    local output_format="console"
    local verbose=""
    
    # 引数解析
    while [[ $# -gt 0 ]]; do
        case $1 in
            --resources)
                resources_file="$2"
                shift 2
                ;;
            --config)
                config_file="$2"
                shift 2
                ;;
            --git-info)
                git_info_file="$2"
                shift 2
                ;;
            --output)
                output_format="$2"
                shift 2
                ;;
            --verbose)
                verbose="--verbose"
                shift
                ;;
            *)
                shift
                ;;
        esac
    done
    
    if [[ ! -f "$resources_file" ]]; then
        log_error "リソース設定ファイルが見つかりません: $resources_file"
        log_info "先に discover コマンドを実行してください"
        exit 1
    fi
    
    log_step "デプロイチェックを実行中..."
    
    local cmd="python3 $EC2_DIR/deploy_checker.py --resources $resources_file --output $output_format"
    
    if [[ -n "$config_file" ]]; then
        cmd="$cmd --config $config_file"
    fi
    
    if [[ -n "$git_info_file" ]]; then
        cmd="$cmd --git-info $git_info_file"
    fi
    
    if [[ -n "$verbose" ]]; then
        cmd="$cmd --verbose"
    fi
    
    eval "$cmd"
}

# クイック実行
cmd_quick() {
    log_step "クイック実行を開始します..."
    
    # 検出
    cmd_discover
    
    echo ""
    
    # チェック（バージョンチェックはスキップ）
    log_step "デプロイチェックを実行中 (バージョンチェックなし)..."
    
    python3 "$EC2_DIR/deploy_checker.py" \
        --resources "$CONFIG_DIR/resources.yaml" \
        --check-resources \
        --check-alb \
        --check-efs \
        --check-env \
        --verbose
}

# メイン
main() {
    if [[ $# -eq 0 ]]; then
        usage
    fi
    
    local command="$1"
    shift
    
    case "$command" in
        setup)
            cmd_setup
            ;;
        discover)
            cmd_discover
            ;;
        check)
            cmd_check "$@"
            ;;
        quick)
            cmd_quick
            ;;
        help|--help|-h)
            usage
            ;;
        *)
            log_error "不明なコマンド: $command"
            usage
            ;;
    esac
}

main "$@"
