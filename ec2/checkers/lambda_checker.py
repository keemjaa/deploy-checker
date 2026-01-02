"""
Lambda関数のチェッカー
"""

import boto3
import hashlib
import base64
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
from enum import Enum


class CheckStatus(Enum):
    """チェック結果ステータス"""
    PASS = "PASS"
    FAIL = "FAIL"
    WARN = "WARN"
    SKIP = "SKIP"
    ERROR = "ERROR"


@dataclass
class CheckResult:
    """個別チェック結果"""
    category: str
    resource_name: str
    check_type: str
    status: CheckStatus
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    expected: Optional[str] = None
    actual: Optional[str] = None


class LambdaChecker:
    """Lambda関数のチェッカー"""
    
    def __init__(self, region: Optional[str] = None):
        self.client = boto3.client('lambda', region_name=region) if region else boto3.client('lambda')
        self._function_cache: Dict[str, Dict] = {}
    
    def _get_function(self, function_name: str) -> Optional[Dict]:
        """Lambda関数の情報を取得（キャッシュ付き）"""
        if function_name not in self._function_cache:
            try:
                response = self.client.get_function(FunctionName=function_name)
                self._function_cache[function_name] = response
            except self.client.exceptions.ResourceNotFoundException:
                self._function_cache[function_name] = None
            except Exception as e:
                raise e
        return self._function_cache[function_name]
    
    def check_exists(self, function_name: str) -> CheckResult:
        """Lambda関数の存在確認"""
        try:
            func = self._get_function(function_name)
            if func:
                return CheckResult(
                    category="Lambda",
                    resource_name=function_name,
                    check_type="exists",
                    status=CheckStatus.PASS,
                    message="Lambda関数が存在します",
                    details={
                        'arn': func['Configuration']['FunctionArn'],
                        'runtime': func['Configuration']['Runtime'],
                        'handler': func['Configuration']['Handler'],
                        'last_modified': func['Configuration']['LastModified'],
                    }
                )
            else:
                return CheckResult(
                    category="Lambda",
                    resource_name=function_name,
                    check_type="exists",
                    status=CheckStatus.FAIL,
                    message="Lambda関数が見つかりません"
                )
        except Exception as e:
            return CheckResult(
                category="Lambda",
                resource_name=function_name,
                check_type="exists",
                status=CheckStatus.ERROR,
                message=f"エラー: {str(e)}"
            )
    
    def check_version(self, function_name: str, git_data: Dict, lambda_config: Dict) -> CheckResult:
        """デプロイされたコードのバージョンをGitと比較"""
        try:
            func = self._get_function(function_name)
            if not func:
                return CheckResult(
                    category="Lambda",
                    resource_name=function_name,
                    check_type="version",
                    status=CheckStatus.SKIP,
                    message="Lambda関数が見つからないためスキップ"
                )
            
            # Lambda側のコードハッシュ
            code_sha256 = func['Configuration']['CodeSha256']
            
            # Git側の情報
            git_commit = git_data.get('commit_short', 'unknown')
            git_branch = git_data.get('branch', 'unknown')
            has_changes = git_data.get('has_uncommitted_changes', False)
            
            # Lambdaのタグからデプロイ情報を取得
            tags = func.get('Tags', {})
            deployed_commit = tags.get('GitCommit', 'unknown')
            deployed_branch = tags.get('GitBranch', 'unknown')
            
            # 比較
            expected_branch = lambda_config.get('git_branch', 'main')
            
            details = {
                'lambda_code_sha256': code_sha256,
                'deployed_commit': deployed_commit,
                'deployed_branch': deployed_branch,
                'git_commit': git_commit,
                'git_branch': git_branch,
                'expected_branch': expected_branch,
                'has_uncommitted_changes': has_changes,
            }
            
            # コミットの一致確認
            if deployed_commit != 'unknown' and deployed_commit == git_commit:
                if has_changes:
                    return CheckResult(
                        category="Lambda",
                        resource_name=function_name,
                        check_type="version",
                        status=CheckStatus.WARN,
                        message="コミットは一致しますが、未コミットの変更があります",
                        expected=git_commit,
                        actual=deployed_commit,
                        details=details
                    )
                return CheckResult(
                    category="Lambda",
                    resource_name=function_name,
                    check_type="version",
                    status=CheckStatus.PASS,
                    message="Gitコミットが一致しています",
                    expected=git_commit,
                    actual=deployed_commit,
                    details=details
                )
            elif deployed_commit == 'unknown':
                return CheckResult(
                    category="Lambda",
                    resource_name=function_name,
                    check_type="version",
                    status=CheckStatus.WARN,
                    message="Lambdaにデプロイ情報タグがありません (GitCommitタグを推奨)",
                    expected=git_commit,
                    actual="タグなし",
                    details=details
                )
            else:
                return CheckResult(
                    category="Lambda",
                    resource_name=function_name,
                    check_type="version",
                    status=CheckStatus.FAIL,
                    message="Gitコミットが一致しません",
                    expected=git_commit,
                    actual=deployed_commit,
                    details=details
                )
                
        except Exception as e:
            return CheckResult(
                category="Lambda",
                resource_name=function_name,
                check_type="version",
                status=CheckStatus.ERROR,
                message=f"エラー: {str(e)}"
            )
    
    def get_environment_variables(self, function_name: str) -> Optional[Dict[str, str]]:
        """Lambda関数の環境変数を取得"""
        try:
            func = self._get_function(function_name)
            if not func:
                return None
            return func['Configuration'].get('Environment', {}).get('Variables', {})
        except Exception:
            return None
    
    def list_all_functions(self, prefix: str = "") -> list:
        """全てのLambda関数を一覧取得"""
        functions = []
        paginator = self.client.get_paginator('list_functions')
        
        for page in paginator.paginate():
            for func in page['Functions']:
                name = func['FunctionName']
                if prefix and not name.startswith(prefix):
                    continue
                functions.append({
                    'name': name,
                    'arn': func['FunctionArn'],
                    'runtime': func['Runtime'],
                    'handler': func['Handler'],
                    'last_modified': func['LastModified'],
                })
        
        return functions
