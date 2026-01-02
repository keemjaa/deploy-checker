"""
ECSサービスのチェッカー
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


class ECSChecker:
    """ECSサービスのチェッカー"""
    
    def __init__(self, region: Optional[str] = None):
        self.client = boto3.client('ecs', region_name=region) if region else boto3.client('ecs')
        self._service_cache: Dict[str, Dict] = {}
        self._task_def_cache: Dict[str, Dict] = {}
    
    def _get_service(self, cluster: str, service: str) -> Optional[Dict]:
        """ECSサービスの情報を取得（キャッシュ付き）"""
        cache_key = f"{cluster}/{service}"
        if cache_key not in self._service_cache:
            try:
                response = self.client.describe_services(
                    cluster=cluster,
                    services=[service]
                )
                services = response.get('services', [])
                if services and services[0].get('status') != 'INACTIVE':
                    self._service_cache[cache_key] = services[0]
                else:
                    self._service_cache[cache_key] = None
            except Exception:
                self._service_cache[cache_key] = None
        return self._service_cache[cache_key]
    
    def _get_task_definition(self, task_def_arn: str) -> Optional[Dict]:
        """タスク定義を取得（キャッシュ付き）"""
        if task_def_arn not in self._task_def_cache:
            try:
                response = self.client.describe_task_definition(
                    taskDefinition=task_def_arn
                )
                self._task_def_cache[task_def_arn] = response['taskDefinition']
            except Exception:
                self._task_def_cache[task_def_arn] = None
        return self._task_def_cache[task_def_arn]
    
    def check_exists(self, cluster: str, service: str) -> CheckResult:
        """ECSサービスの存在確認"""
        resource_id = f"{cluster}/{service}"
        try:
            svc = self._get_service(cluster, service)
            if svc:
                # 実行中のタスク数もチェック
                running_count = svc.get('runningCount', 0)
                desired_count = svc.get('desiredCount', 0)
                
                details = {
                    'arn': svc['serviceArn'],
                    'status': svc['status'],
                    'running_count': running_count,
                    'desired_count': desired_count,
                    'task_definition': svc['taskDefinition'],
                    'launch_type': svc.get('launchType', 'N/A'),
                }
                
                if running_count < desired_count:
                    return CheckResult(
                        category="ECS",
                        resource_name=resource_id,
                        check_type="exists",
                        status=CheckStatus.WARN,
                        message=f"サービスは存在しますが、タスク数が不足 ({running_count}/{desired_count})",
                        details=details
                    )
                
                return CheckResult(
                    category="ECS",
                    resource_name=resource_id,
                    check_type="exists",
                    status=CheckStatus.PASS,
                    message="ECSサービスが正常に稼働しています",
                    details=details
                )
            else:
                return CheckResult(
                    category="ECS",
                    resource_name=resource_id,
                    check_type="exists",
                    status=CheckStatus.FAIL,
                    message="ECSサービスが見つかりません"
                )
        except Exception as e:
            return CheckResult(
                category="ECS",
                resource_name=resource_id,
                check_type="exists",
                status=CheckStatus.ERROR,
                message=f"エラー: {str(e)}"
            )
    
    def check_version(self, cluster: str, service: str, git_data: Dict, svc_config: Dict) -> CheckResult:
        """デプロイされたコードのバージョンをGitと比較"""
        resource_id = f"{cluster}/{service}"
        try:
            svc = self._get_service(cluster, service)
            if not svc:
                return CheckResult(
                    category="ECS",
                    resource_name=resource_id,
                    check_type="version",
                    status=CheckStatus.SKIP,
                    message="ECSサービスが見つからないためスキップ"
                )
            
            # タスク定義を取得
            task_def = self._get_task_definition(svc['taskDefinition'])
            if not task_def:
                return CheckResult(
                    category="ECS",
                    resource_name=resource_id,
                    check_type="version",
                    status=CheckStatus.ERROR,
                    message="タスク定義を取得できません"
                )
            
            # コンテナ定義からイメージタグを取得
            containers = task_def.get('containerDefinitions', [])
            image_tags = []
            deployed_commit = None
            
            for container in containers:
                image = container.get('image', '')
                image_tags.append(image)
                # イメージタグからコミット情報を抽出 (例: myapp:abc1234)
                if ':' in image:
                    tag = image.split(':')[-1]
                    # コミットハッシュのような形式かチェック
                    if len(tag) >= 7 and tag.isalnum():
                        deployed_commit = tag
            
            # Docker Labels からコミット情報を取得する方法もある
            docker_labels = {}
            for container in containers:
                labels = container.get('dockerLabels', {})
                docker_labels.update(labels)
            
            if not deployed_commit:
                deployed_commit = docker_labels.get('git.commit', 'unknown')
            
            # Git側の情報
            git_commit = git_data.get('commit_short', 'unknown')
            git_branch = git_data.get('branch', 'unknown')
            has_changes = git_data.get('has_uncommitted_changes', False)
            
            details = {
                'task_definition': svc['taskDefinition'],
                'images': image_tags,
                'docker_labels': docker_labels,
                'deployed_commit': deployed_commit,
                'git_commit': git_commit,
                'git_branch': git_branch,
                'has_uncommitted_changes': has_changes,
            }
            
            # コミットの一致確認
            if deployed_commit != 'unknown' and deployed_commit == git_commit:
                if has_changes:
                    return CheckResult(
                        category="ECS",
                        resource_name=resource_id,
                        check_type="version",
                        status=CheckStatus.WARN,
                        message="コミットは一致しますが、未コミットの変更があります",
                        expected=git_commit,
                        actual=deployed_commit,
                        details=details
                    )
                return CheckResult(
                    category="ECS",
                    resource_name=resource_id,
                    check_type="version",
                    status=CheckStatus.PASS,
                    message="Gitコミットが一致しています",
                    expected=git_commit,
                    actual=deployed_commit,
                    details=details
                )
            elif deployed_commit == 'unknown':
                return CheckResult(
                    category="ECS",
                    resource_name=resource_id,
                    check_type="version",
                    status=CheckStatus.WARN,
                    message="コンテナイメージにコミット情報がありません (タグまたはLabelsを推奨)",
                    expected=git_commit,
                    actual="不明",
                    details=details
                )
            else:
                return CheckResult(
                    category="ECS",
                    resource_name=resource_id,
                    check_type="version",
                    status=CheckStatus.FAIL,
                    message="Gitコミットが一致しません",
                    expected=git_commit,
                    actual=deployed_commit,
                    details=details
                )
                
        except Exception as e:
            return CheckResult(
                category="ECS",
                resource_name=resource_id,
                check_type="version",
                status=CheckStatus.ERROR,
                message=f"エラー: {str(e)}"
            )
    
    def get_task_definition(self, cluster: str, service: str) -> Optional[Dict]:
        """タスク定義を取得"""
        svc = self._get_service(cluster, service)
        if not svc:
            return None
        return self._get_task_definition(svc['taskDefinition'])
    
    def get_environment_variables(self, cluster: str, service: str) -> Dict[str, Dict[str, str]]:
        """ECSサービスの環境変数を取得（コンテナごと）"""
        task_def = self.get_task_definition(cluster, service)
        if not task_def:
            return {}
        
        result = {}
        for container in task_def.get('containerDefinitions', []):
            env_vars = {}
            for env in container.get('environment', []):
                env_vars[env['name']] = env['value']
            result[container['name']] = env_vars
        
        return result
    
    def list_all_services(self, cluster_filter: List[str] = None) -> List[Dict]:
        """全てのECSサービスを一覧取得"""
        services = []
        
        # クラスタ一覧を取得
        clusters_response = self.client.list_clusters()
        cluster_arns = clusters_response.get('clusterArns', [])
        
        for cluster_arn in cluster_arns:
            cluster_name = cluster_arn.split('/')[-1]
            
            # フィルタ適用
            if cluster_filter and cluster_name not in cluster_filter:
                continue
            
            # サービス一覧を取得
            paginator = self.client.get_paginator('list_services')
            for page in paginator.paginate(cluster=cluster_arn):
                service_arns = page.get('serviceArns', [])
                if not service_arns:
                    continue
                
                # サービス詳細を取得
                svc_response = self.client.describe_services(
                    cluster=cluster_arn,
                    services=service_arns
                )
                for svc in svc_response.get('services', []):
                    if svc.get('status') == 'INACTIVE':
                        continue
                    services.append({
                        'cluster': cluster_name,
                        'name': svc['serviceName'],
                        'arn': svc['serviceArn'],
                        'status': svc['status'],
                        'running_count': svc['runningCount'],
                        'desired_count': svc['desiredCount'],
                        'task_definition': svc['taskDefinition'],
                    })
        
        return services
