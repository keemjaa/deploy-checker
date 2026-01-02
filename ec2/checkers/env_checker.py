"""
環境変数のチェッカー (Lambda/ECS)
"""

import boto3
from typing import Dict, Any, Optional, List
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


class EnvChecker:
    """環境変数のチェッカー"""
    
    def __init__(self, region: Optional[str] = None):
        self.lambda_client = boto3.client('lambda', region_name=region) if region else boto3.client('lambda')
        self.ecs_client = boto3.client('ecs', region_name=region) if region else boto3.client('ecs')
    
    def check_lambda_env(
        self,
        function_name: str,
        expected_env: Dict[str, str],
        strict: bool = False
    ) -> List[CheckResult]:
        """Lambda関数の環境変数をチェック
        
        Args:
            function_name: Lambda関数名
            expected_env: 期待する環境変数 {key: value}
            strict: Trueの場合、余分な環境変数があればWARNを出す
        """
        resource_id = function_name
        results = []
        
        try:
            response = self.lambda_client.get_function(FunctionName=function_name)
            actual_env = response['Configuration'].get('Environment', {}).get('Variables', {})
            
            # 期待する環境変数のチェック
            for key, expected_value in expected_env.items():
                if key not in actual_env:
                    results.append(CheckResult(
                        category="ENV",
                        resource_name=f"{resource_id}",
                        check_type=f"env:{key}",
                        status=CheckStatus.FAIL,
                        message=f"環境変数 '{key}' が設定されていません",
                        expected=expected_value,
                        actual="NOT_SET"
                    ))
                elif actual_env[key] == expected_value:
                    results.append(CheckResult(
                        category="ENV",
                        resource_name=f"{resource_id}",
                        check_type=f"env:{key}",
                        status=CheckStatus.PASS,
                        message=f"環境変数 '{key}' が一致しています",
                        expected=expected_value,
                        actual=actual_env[key]
                    ))
                else:
                    results.append(CheckResult(
                        category="ENV",
                        resource_name=f"{resource_id}",
                        check_type=f"env:{key}",
                        status=CheckStatus.FAIL,
                        message=f"環境変数 '{key}' の値が一致しません",
                        expected=expected_value,
                        actual=actual_env[key]
                    ))
            
            # strict モード: 余分な環境変数のチェック
            if strict:
                extra_keys = set(actual_env.keys()) - set(expected_env.keys())
                if extra_keys:
                    results.append(CheckResult(
                        category="ENV",
                        resource_name=resource_id,
                        check_type="env:extra",
                        status=CheckStatus.WARN,
                        message=f"期待していない環境変数があります: {', '.join(sorted(extra_keys))}",
                        details={'extra_keys': list(extra_keys)}
                    ))
            
        except self.lambda_client.exceptions.ResourceNotFoundException:
            results.append(CheckResult(
                category="ENV",
                resource_name=resource_id,
                check_type="env",
                status=CheckStatus.SKIP,
                message="Lambda関数が見つかりません"
            ))
        except Exception as e:
            results.append(CheckResult(
                category="ENV",
                resource_name=resource_id,
                check_type="env",
                status=CheckStatus.ERROR,
                message=f"エラー: {str(e)}"
            ))
        
        return results
    
    def check_ecs_env(
        self,
        cluster: str,
        service: str,
        expected_env: Dict[str, str],
        container_name: Optional[str] = None,
        strict: bool = False
    ) -> List[CheckResult]:
        """ECSサービスの環境変数をチェック
        
        Args:
            cluster: ECSクラスタ名
            service: ECSサービス名
            expected_env: 期待する環境変数 {key: value}
            container_name: 対象のコンテナ名（省略時は全コンテナをチェック）
            strict: Trueの場合、余分な環境変数があればWARNを出す
        """
        resource_id = f"{cluster}/{service}"
        results = []
        
        try:
            # サービス情報を取得
            svc_response = self.ecs_client.describe_services(
                cluster=cluster,
                services=[service]
            )
            services = svc_response.get('services', [])
            
            if not services:
                results.append(CheckResult(
                    category="ENV",
                    resource_name=resource_id,
                    check_type="env",
                    status=CheckStatus.SKIP,
                    message="ECSサービスが見つかりません"
                ))
                return results
            
            # タスク定義を取得
            task_def_arn = services[0]['taskDefinition']
            task_def_response = self.ecs_client.describe_task_definition(
                taskDefinition=task_def_arn
            )
            task_def = task_def_response.get('taskDefinition', {})
            containers = task_def.get('containerDefinitions', [])
            
            if container_name:
                # 特定のコンテナのみチェック
                containers = [c for c in containers if c['name'] == container_name]
                if not containers:
                    results.append(CheckResult(
                        category="ENV",
                        resource_name=resource_id,
                        check_type="env",
                        status=CheckStatus.FAIL,
                        message=f"コンテナ '{container_name}' が見つかりません"
                    ))
                    return results
            
            # 各コンテナの環境変数をチェック
            for container in containers:
                container_name = container['name']
                
                # 環境変数を辞書に変換
                actual_env = {}
                for env in container.get('environment', []):
                    actual_env[env['name']] = env['value']
                
                # Secrets (SSM/Secrets Manager) も確認
                secrets = {}
                for secret in container.get('secrets', []):
                    secrets[secret['name']] = secret['valueFrom']
                
                # 期待する環境変数のチェック
                for key, expected_value in expected_env.items():
                    full_resource_id = f"{resource_id}/{container_name}"
                    
                    if key in actual_env:
                        if actual_env[key] == expected_value:
                            results.append(CheckResult(
                                category="ENV",
                                resource_name=full_resource_id,
                                check_type=f"env:{key}",
                                status=CheckStatus.PASS,
                                message=f"環境変数 '{key}' が一致しています",
                                expected=expected_value,
                                actual=actual_env[key]
                            ))
                        else:
                            results.append(CheckResult(
                                category="ENV",
                                resource_name=full_resource_id,
                                check_type=f"env:{key}",
                                status=CheckStatus.FAIL,
                                message=f"環境変数 '{key}' の値が一致しません",
                                expected=expected_value,
                                actual=actual_env[key]
                            ))
                    elif key in secrets:
                        # シークレット参照の場合
                        results.append(CheckResult(
                            category="ENV",
                            resource_name=full_resource_id,
                            check_type=f"env:{key}",
                            status=CheckStatus.WARN,
                            message=f"環境変数 '{key}' はSecrets参照です (値の比較不可)",
                            expected=expected_value,
                            actual=f"secrets:{secrets[key]}",
                            details={'secret_arn': secrets[key]}
                        ))
                    else:
                        results.append(CheckResult(
                            category="ENV",
                            resource_name=full_resource_id,
                            check_type=f"env:{key}",
                            status=CheckStatus.FAIL,
                            message=f"環境変数 '{key}' が設定されていません",
                            expected=expected_value,
                            actual="NOT_SET"
                        ))
                
                # strict モード
                if strict:
                    extra_keys = set(actual_env.keys()) - set(expected_env.keys())
                    if extra_keys:
                        results.append(CheckResult(
                            category="ENV",
                            resource_name=f"{resource_id}/{container_name}",
                            check_type="env:extra",
                            status=CheckStatus.WARN,
                            message=f"期待していない環境変数があります: {', '.join(sorted(extra_keys))}",
                            details={'extra_keys': list(extra_keys)}
                        ))
                        
        except Exception as e:
            results.append(CheckResult(
                category="ENV",
                resource_name=resource_id,
                check_type="env",
                status=CheckStatus.ERROR,
                message=f"エラー: {str(e)}"
            ))
        
        return results
    
    def get_lambda_env(self, function_name: str) -> Optional[Dict[str, str]]:
        """Lambda関数の環境変数を取得"""
        try:
            response = self.lambda_client.get_function(FunctionName=function_name)
            return response['Configuration'].get('Environment', {}).get('Variables', {})
        except Exception:
            return None
    
    def get_ecs_env(self, cluster: str, service: str) -> Dict[str, Dict[str, str]]:
        """ECSサービスの環境変数を取得 (コンテナ名 -> 環境変数のdict)"""
        try:
            svc_response = self.ecs_client.describe_services(
                cluster=cluster,
                services=[service]
            )
            services = svc_response.get('services', [])
            if not services:
                return {}
            
            task_def_arn = services[0]['taskDefinition']
            task_def_response = self.ecs_client.describe_task_definition(
                taskDefinition=task_def_arn
            )
            task_def = task_def_response.get('taskDefinition', {})
            
            result = {}
            for container in task_def.get('containerDefinitions', []):
                env_vars = {}
                for env in container.get('environment', []):
                    env_vars[env['name']] = env['value']
                result[container['name']] = env_vars
            
            return result
        except Exception:
            return {}
