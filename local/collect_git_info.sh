#!/bin/bash
#
# Git情報収集スクリプト
# 複数のGitリポジトリからバージョン情報を収集してYAML形式で出力
#
# 使用方法:
#   ./collect_git_info.sh /path/to/repos/dir
#   ./collect_git_info.sh /path/to/repo1 /path/to/repo2
#

set -e

# 色付き出力
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1" >&2
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1" >&2
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1" >&2
}

# JARファイルのハッシュを計算
get_jar_hash() {
    local jar_path="$1"
    if [[ -f "$jar_path" ]]; then
        sha256sum "$jar_path" | cut -d' ' -f1
    else
        echo "NOT_FOUND"
    fi
}

# Gitリポジトリの情報を取得
get_git_info() {
    local repo_path="$1"
    local repo_name=$(basename "$repo_path")
    
    if [[ ! -d "$repo_path/.git" ]]; then
        log_warn "Not a git repository: $repo_path"
        return
    fi
    
    cd "$repo_path"
    
    local current_branch=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "UNKNOWN")
    local commit_hash=$(git rev-parse HEAD 2>/dev/null || echo "UNKNOWN")
    local commit_short=$(git rev-parse --short HEAD 2>/dev/null || echo "UNKNOWN")
    local commit_date=$(git log -1 --format=%ci 2>/dev/null || echo "UNKNOWN")
    local commit_message=$(git log -1 --format=%s 2>/dev/null | head -c 100 || echo "UNKNOWN")
    local tags=$(git tag --points-at HEAD 2>/dev/null | tr '\n' ',' | sed 's/,$//')
    
    # 未コミットの変更があるか
    local has_changes="false"
    if ! git diff-index --quiet HEAD -- 2>/dev/null; then
        has_changes="true"
    fi
    
    echo "  $repo_name:"
    echo "    path: \"$repo_path\""
    echo "    branch: \"$current_branch\""
    echo "    commit_hash: \"$commit_hash\""
    echo "    commit_short: \"$commit_short\""
    echo "    commit_date: \"$commit_date\""
    echo "    commit_message: \"$commit_message\""
    echo "    tags: \"$tags\""
    echo "    has_uncommitted_changes: $has_changes"
    
    # JARファイルを検索
    echo "    jars:"
    find . -name "*.jar" -type f 2>/dev/null | while read jar; do
        local jar_relative="${jar#./}"
        local jar_hash=$(get_jar_hash "$jar")
        local jar_size=$(stat -f%z "$jar" 2>/dev/null || stat -c%s "$jar" 2>/dev/null || echo "0")
        echo "      - path: \"$jar_relative\""
        echo "        hash: \"$jar_hash\""
        echo "        size: $jar_size"
    done
    
    cd - > /dev/null
}

# メイン処理
main() {
    if [[ $# -eq 0 ]]; then
        echo "使用方法: $0 <repo_path> [repo_path2] ..." >&2
        echo "  または: $0 <directory_containing_repos>" >&2
        exit 1
    fi
    
    echo "# Git Repository Information"
    echo "# Generated: $(date -Iseconds)"
    echo "# Host: $(hostname)"
    echo ""
    echo "repositories:"
    
    for path in "$@"; do
        if [[ -d "$path/.git" ]]; then
            # 単一のリポジトリ
            log_info "Processing repository: $path"
            get_git_info "$path"
        elif [[ -d "$path" ]]; then
            # ディレクトリ内のリポジトリを検索
            log_info "Searching for repositories in: $path"
            for repo in "$path"/*; do
                if [[ -d "$repo/.git" ]]; then
                    log_info "Processing repository: $repo"
                    get_git_info "$repo"
                fi
            done
        else
            log_error "Path not found: $path"
        fi
    done
}

main "$@"
