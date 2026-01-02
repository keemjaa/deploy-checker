"""
EFS設定のチェッカー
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


class EFSChecker:
    """EFS設定のチェッカー"""
    
    def __init__(self, region: Optional[str] = None):
        self.efs_client = boto3.client('efs', region_name=region) if region else boto3.client('efs')
        self.ecs_client = boto3.client('ecs', region_name=region) if region else boto3.client('ecs')
        self._fs_cache: Dict[str, Dict] = {}
        self._ap_cache: Dict[str, Dict] = {}
    
    def _get_file_system(self, file_system_id: str) -> Optional[Dict]:
        """EFSファイルシステムの情報を取得（キャッシュ付き）"""
        if file_system_id not in self._fs_cache:
            try:
                response = self.efs_client.describe_file_systems(
                    FileSystemId=file_system_id
                )
                file_systems = response.get('FileSystems', [])
                self._fs_cache[file_system_id] = file_systems[0] if file_systems else None
            except Exception:
                self._fs_cache[file_system_id] = None
        return self._fs_cache[file_system_id]
    
    def _get_access_point(self, access_point_id: str) -> Optional[Dict]:
        """EFSアクセスポイントの情報を取得（キャッシュ付き）"""
        if access_point_id not in self._ap_cache:
            try:
                response = self.efs_client.describe_access_points(
                    AccessPointId=access_point_id
                )
                access_points = response.get('AccessPoints', [])
                self._ap_cache[access_point_id] = access_points[0] if access_points else None
            except Exception:
                self._ap_cache[access_point_id] = None
        return self._ap_cache[access_point_id]
    
    def _get_task_definition(self, cluster: str, service: str) -> Optional[Dict]:
        """ECSサービスのタスク定義を取得"""
        try:
            svc_response = self.ecs_client.describe_services(
                cluster=cluster,
                services=[service]
            )
            services = svc_response.get('services', [])
            if not services:
                return None
            
            task_def_arn = services[0]['taskDefinition']
            task_def_response = self.ecs_client.describe_task_definition(
                taskDefinition=task_def_arn
            )
            return task_def_response.get('taskDefinition')
        except Exception:
            return None
    
    def check_efs_mount(
        self,
        cluster: str,
        service: str,
        expected_file_system_id: str,
        expected_mount_point: Optional[str] = None,
        expected_access_point_id: Optional[str] = None
    ) -> List[CheckResult]:
        """ECSタスクのEFSマウント設定をチェック"""
        resource_id = f"{cluster}/{service}"
        results = []
        
        try:
            # タスク定義を取得
            task_def = self._get_task_definition(cluster, service)
            if not task_def:
                results.append(CheckResult(
                    category="EFS",
                    resource_name=resource_id,
                    check_type="task_definition",
                    status=CheckStatus.ERROR,
                    message="タスク定義を取得できません"
                ))
                return results
            
            # ボリューム定義からEFS設定を探す
            volumes = task_def.get('volumes', [])
            efs_volumes = []
            
            for volume in volumes:
                efs_config = volume.get('efsVolumeConfiguration')
                if efs_config:
                    efs_volumes.append({
                        'name': volume['name'],
                        'file_system_id': efs_config.get('fileSystemId'),
                        'root_directory': efs_config.get('rootDirectory', '/'),
                        'transit_encryption': efs_config.get('transitEncryption', 'DISABLED'),
                        'access_point_id': efs_config.get('authorizationConfig', {}).get('accessPointId'),
                    })
            
            if not efs_volumes:
                results.append(CheckResult(
                    category="EFS",
                    resource_name=resource_id,
                    check_type="efs_volume",
                    status=CheckStatus.FAIL,
                    message="EFSボリュームが設定されていません",
                    expected=expected_file_system_id,
                    actual="なし"
                ))
                return results
            
            # 期待するファイルシステムが設定されているか確認
            found_fs = None
            for vol in efs_volumes:
                if vol['file_system_id'] == expected_file_system_id:
                    found_fs = vol
                    break
            
            if found_fs:
                results.append(CheckResult(
                    category="EFS",
                    resource_name=resource_id,
                    check_type="file_system_id",
                    status=CheckStatus.PASS,
                    message=f"EFSファイルシステムが正しく設定されています: {expected_file_system_id}",
                    details=found_fs
                ))
                
                # アクセスポイントチェック
                if expected_access_point_id:
                    actual_ap = found_fs.get('access_point_id')
                    if actual_ap == expected_access_point_id:
                        results.append(CheckResult(
                            category="EFS",
                            resource_name=resource_id,
                            check_type="access_point",
                            status=CheckStatus.PASS,
                            message=f"アクセスポイントが正しく設定されています: {expected_access_point_id}",
                            expected=expected_access_point_id,
                            actual=actual_ap
                        ))
                    else:
                        results.append(CheckResult(
                            category="EFS",
                            resource_name=resource_id,
                            check_type="access_point",
                            status=CheckStatus.FAIL,
                            message="アクセスポイントが一致しません",
                            expected=expected_access_point_id,
                            actual=actual_ap or "なし"
                        ))
            else:
                # 設定されているファイルシステムIDをリストアップ
                configured_fs_ids = [v['file_system_id'] for v in efs_volumes]
                results.append(CheckResult(
                    category="EFS",
                    resource_name=resource_id,
                    check_type="file_system_id",
                    status=CheckStatus.FAIL,
                    message="期待するEFSファイルシステムが設定されていません",
                    expected=expected_file_system_id,
                    actual=', '.join(configured_fs_ids),
                    details={'configured_volumes': efs_volumes}
                ))
            
            # マウントポイントチェック
            if expected_mount_point:
                container_defs = task_def.get('containerDefinitions', [])
                mount_points_found = []
                
                for container in container_defs:
                    for mount in container.get('mountPoints', []):
                        mount_points_found.append({
                            'container': container['name'],
                            'source_volume': mount['sourceVolume'],
                            'container_path': mount['containerPath'],
                            'read_only': mount.get('readOnly', False),
                        })
                
                # 期待するマウントポイントがあるか
                mount_path_found = any(
                    mp['container_path'] == expected_mount_point 
                    for mp in mount_points_found
                )
                
                if mount_path_found:
                    results.append(CheckResult(
                        category="EFS",
                        resource_name=resource_id,
                        check_type="mount_point",
                        status=CheckStatus.PASS,
                        message=f"マウントポイントが正しく設定されています: {expected_mount_point}",
                        details={'mount_points': mount_points_found}
                    ))
                else:
                    actual_paths = [mp['container_path'] for mp in mount_points_found]
                    results.append(CheckResult(
                        category="EFS",
                        resource_name=resource_id,
                        check_type="mount_point",
                        status=CheckStatus.FAIL,
                        message="期待するマウントポイントが設定されていません",
                        expected=expected_mount_point,
                        actual=', '.join(actual_paths) if actual_paths else "なし",
                        details={'mount_points': mount_points_found}
                    ))
            
            # EFSファイルシステムの状態チェック
            fs_status_result = self._check_file_system_status(expected_file_system_id, resource_id)
            results.append(fs_status_result)
            
        except Exception as e:
            results.append(CheckResult(
                category="EFS",
                resource_name=resource_id,
                check_type="efs_mount",
                status=CheckStatus.ERROR,
                message=f"エラー: {str(e)}"
            ))
        
        return results
    
    def _check_file_system_status(self, file_system_id: str, resource_id: str) -> CheckResult:
        """EFSファイルシステムの状態をチェック"""
        try:
            fs = self._get_file_system(file_system_id)
            if not fs:
                return CheckResult(
                    category="EFS",
                    resource_name=resource_id,
                    check_type="file_system_status",
                    status=CheckStatus.FAIL,
                    message=f"EFSファイルシステムが見つかりません: {file_system_id}"
                )
            
            lifecycle_state = fs.get('LifeCycleState', 'unknown')
            
            details = {
                'file_system_id': file_system_id,
                'lifecycle_state': lifecycle_state,
                'size_in_bytes': fs.get('SizeInBytes', {}).get('Value', 0),
                'performance_mode': fs.get('PerformanceMode', 'N/A'),
                'throughput_mode': fs.get('ThroughputMode', 'N/A'),
                'encrypted': fs.get('Encrypted', False),
            }
            
            if lifecycle_state == 'available':
                return CheckResult(
                    category="EFS",
                    resource_name=resource_id,
                    check_type="file_system_status",
                    status=CheckStatus.PASS,
                    message="EFSファイルシステムは利用可能です",
                    details=details
                )
            else:
                return CheckResult(
                    category="EFS",
                    resource_name=resource_id,
                    check_type="file_system_status",
                    status=CheckStatus.WARN,
                    message=f"EFSファイルシステムの状態: {lifecycle_state}",
                    details=details
                )
                
        except Exception as e:
            return CheckResult(
                category="EFS",
                resource_name=resource_id,
                check_type="file_system_status",
                status=CheckStatus.ERROR,
                message=f"EFS状態チェックエラー: {str(e)}"
            )
