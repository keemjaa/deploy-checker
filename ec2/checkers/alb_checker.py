"""
ALB/ターゲットグループのチェッカー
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


class ALBChecker:
    """ALB/ターゲットグループのチェッカー"""
    
    def __init__(self, region: Optional[str] = None):
        self.client = boto3.client('elbv2', region_name=region) if region else boto3.client('elbv2')
        self._tg_cache: Dict[str, Dict] = {}
        self._health_cache: Dict[str, List] = {}
    
    def _get_target_group(self, target_group_arn: str) -> Optional[Dict]:
        """ターゲットグループの情報を取得（キャッシュ付き）"""
        if target_group_arn not in self._tg_cache:
            try:
                response = self.client.describe_target_groups(
                    TargetGroupArns=[target_group_arn]
                )
                tgs = response.get('TargetGroups', [])
                self._tg_cache[target_group_arn] = tgs[0] if tgs else None
            except Exception:
                self._tg_cache[target_group_arn] = None
        return self._tg_cache[target_group_arn]
    
    def _get_target_health(self, target_group_arn: str) -> List[Dict]:
        """ターゲットのヘルス状態を取得（キャッシュ付き）"""
        if target_group_arn not in self._health_cache:
            try:
                response = self.client.describe_target_health(
                    TargetGroupArn=target_group_arn
                )
                self._health_cache[target_group_arn] = response.get('TargetHealthDescriptions', [])
            except Exception:
                self._health_cache[target_group_arn] = []
        return self._health_cache[target_group_arn]
    
    def check_target_group(
        self,
        target_group_arn: str,
        expected_port: Optional[int] = None,
        expected_health_check_path: Optional[str] = None,
        cluster: str = "",
        service: str = ""
    ) -> List[CheckResult]:
        """ターゲットグループの設定をチェック"""
        resource_id = f"{cluster}/{service}" if cluster and service else target_group_arn.split('/')[-1]
        results = []
        
        try:
            tg = self._get_target_group(target_group_arn)
            if not tg:
                results.append(CheckResult(
                    category="ALB",
                    resource_name=resource_id,
                    check_type="target_group_exists",
                    status=CheckStatus.FAIL,
                    message="ターゲットグループが見つかりません",
                    expected=target_group_arn,
                    actual="NOT_FOUND"
                ))
                return results
            
            # ターゲットグループ存在確認
            results.append(CheckResult(
                category="ALB",
                resource_name=resource_id,
                check_type="target_group_exists",
                status=CheckStatus.PASS,
                message="ターゲットグループが存在します",
                details={
                    'arn': target_group_arn,
                    'name': tg['TargetGroupName'],
                    'protocol': tg['Protocol'],
                    'port': tg['Port'],
                    'target_type': tg['TargetType'],
                }
            ))
            
            # ポート番号チェック
            if expected_port is not None:
                actual_port = tg['Port']
                if actual_port == expected_port:
                    results.append(CheckResult(
                        category="ALB",
                        resource_name=resource_id,
                        check_type="port",
                        status=CheckStatus.PASS,
                        message=f"ポート番号が一致しています: {actual_port}",
                        expected=str(expected_port),
                        actual=str(actual_port)
                    ))
                else:
                    results.append(CheckResult(
                        category="ALB",
                        resource_name=resource_id,
                        check_type="port",
                        status=CheckStatus.FAIL,
                        message="ポート番号が一致しません",
                        expected=str(expected_port),
                        actual=str(actual_port)
                    ))
            
            # ヘルスチェック設定
            if expected_health_check_path is not None:
                actual_path = tg.get('HealthCheckPath', '')
                if actual_path == expected_health_check_path:
                    results.append(CheckResult(
                        category="ALB",
                        resource_name=resource_id,
                        check_type="health_check_path",
                        status=CheckStatus.PASS,
                        message=f"ヘルスチェックパスが一致しています: {actual_path}",
                        expected=expected_health_check_path,
                        actual=actual_path
                    ))
                else:
                    results.append(CheckResult(
                        category="ALB",
                        resource_name=resource_id,
                        check_type="health_check_path",
                        status=CheckStatus.FAIL,
                        message="ヘルスチェックパスが一致しません",
                        expected=expected_health_check_path,
                        actual=actual_path
                    ))
            
            # ターゲットヘルス状態チェック
            health_results = self._check_target_health(target_group_arn, resource_id)
            results.extend(health_results)
            
        except Exception as e:
            results.append(CheckResult(
                category="ALB",
                resource_name=resource_id,
                check_type="target_group",
                status=CheckStatus.ERROR,
                message=f"エラー: {str(e)}"
            ))
        
        return results
    
    def _check_target_health(self, target_group_arn: str, resource_id: str) -> List[CheckResult]:
        """ターゲットのヘルス状態をチェック"""
        results = []
        
        try:
            health_descriptions = self._get_target_health(target_group_arn)
            
            if not health_descriptions:
                results.append(CheckResult(
                    category="ALB",
                    resource_name=resource_id,
                    check_type="target_health",
                    status=CheckStatus.WARN,
                    message="ターゲットが登録されていません"
                ))
                return results
            
            healthy_count = 0
            unhealthy_count = 0
            unhealthy_targets = []
            
            for desc in health_descriptions:
                target = desc['Target']
                health = desc['TargetHealth']
                state = health['State']
                
                if state == 'healthy':
                    healthy_count += 1
                else:
                    unhealthy_count += 1
                    unhealthy_targets.append({
                        'target_id': target.get('Id', 'unknown'),
                        'port': target.get('Port', 'unknown'),
                        'state': state,
                        'reason': health.get('Reason', 'N/A'),
                        'description': health.get('Description', 'N/A'),
                    })
            
            total = healthy_count + unhealthy_count
            
            if unhealthy_count == 0:
                results.append(CheckResult(
                    category="ALB",
                    resource_name=resource_id,
                    check_type="target_health",
                    status=CheckStatus.PASS,
                    message=f"全ターゲットが正常です ({healthy_count}/{total})",
                    details={
                        'healthy_count': healthy_count,
                        'total_count': total,
                    }
                ))
            elif healthy_count > 0:
                results.append(CheckResult(
                    category="ALB",
                    resource_name=resource_id,
                    check_type="target_health",
                    status=CheckStatus.WARN,
                    message=f"一部のターゲットが異常です ({healthy_count}/{total})",
                    details={
                        'healthy_count': healthy_count,
                        'unhealthy_count': unhealthy_count,
                        'total_count': total,
                        'unhealthy_targets': unhealthy_targets,
                    }
                ))
            else:
                results.append(CheckResult(
                    category="ALB",
                    resource_name=resource_id,
                    check_type="target_health",
                    status=CheckStatus.FAIL,
                    message=f"全ターゲットが異常です (0/{total})",
                    details={
                        'healthy_count': 0,
                        'unhealthy_count': unhealthy_count,
                        'total_count': total,
                        'unhealthy_targets': unhealthy_targets,
                    }
                ))
                
        except Exception as e:
            results.append(CheckResult(
                category="ALB",
                resource_name=resource_id,
                check_type="target_health",
                status=CheckStatus.ERROR,
                message=f"ヘルスチェック取得エラー: {str(e)}"
            ))
        
        return results
    
    def get_load_balancer_for_target_group(self, target_group_arn: str) -> Optional[Dict]:
        """ターゲットグループに紐づくロードバランサーを取得"""
        tg = self._get_target_group(target_group_arn)
        if not tg:
            return None
        
        lb_arns = tg.get('LoadBalancerArns', [])
        if not lb_arns:
            return None
        
        try:
            response = self.client.describe_load_balancers(
                LoadBalancerArns=lb_arns
            )
            lbs = response.get('LoadBalancers', [])
            return lbs[0] if lbs else None
        except Exception:
            return None
