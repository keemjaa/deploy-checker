"""
AWS Systems Manager パラメータストアのチェッカー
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


class ParameterStoreChecker:
    """パラメータストアのチェッカー"""
    
    def __init__(self, region: Optional[str] = None):
        self.client = boto3.client('ssm', region_name=region) if region else boto3.client('ssm')
        self._param_cache: Dict[str, Dict] = {}
    
    def _get_parameter(self, name: str, with_decryption: bool = True) -> Optional[Dict]:
        """パラメータを取得（キャッシュ付き）"""
        cache_key = f"{name}:{with_decryption}"
        if cache_key not in self._param_cache:
            try:
                response = self.client.get_parameter(
                    Name=name,
                    WithDecryption=with_decryption
                )
                self._param_cache[cache_key] = response.get('Parameter')
            except self.client.exceptions.ParameterNotFound:
                self._param_cache[cache_key] = None
            except Exception as e:
                self._param_cache[cache_key] = {'error': str(e)}
        return self._param_cache[cache_key]
    
    def check_parameter(
        self,
        name: str,
        expected_value: Optional[str] = None,
        check_exists_only: bool = False
    ) -> CheckResult:
        """単一のパラメータをチェック"""
        try:
            param = self._get_parameter(name)
            
            if param is None:
                return CheckResult(
                    category="SSM",
                    resource_name=name,
                    check_type="parameter",
                    status=CheckStatus.FAIL,
                    message="パラメータが見つかりません",
                    expected=expected_value or "存在すること",
                    actual="NOT_FOUND"
                )
            
            if 'error' in param:
                return CheckResult(
                    category="SSM",
                    resource_name=name,
                    check_type="parameter",
                    status=CheckStatus.ERROR,
                    message=f"パラメータ取得エラー: {param['error']}"
                )
            
            if check_exists_only:
                return CheckResult(
                    category="SSM",
                    resource_name=name,
                    check_type="parameter",
                    status=CheckStatus.PASS,
                    message="パラメータが存在します",
                    details={
                        'type': param.get('Type'),
                        'version': param.get('Version'),
                        'last_modified': str(param.get('LastModifiedDate', '')),
                    }
                )
            
            actual_value = param.get('Value', '')
            
            if expected_value is None:
                return CheckResult(
                    category="SSM",
                    resource_name=name,
                    check_type="parameter",
                    status=CheckStatus.PASS,
                    message="パラメータが存在します",
                    details={
                        'type': param.get('Type'),
                        'version': param.get('Version'),
                    }
                )
            
            param_type = param.get('Type', 'String')
            display_actual = actual_value if param_type != 'SecureString' else '***SECURE***'
            display_expected = expected_value if param_type != 'SecureString' else '***SECURE***'
            
            if actual_value == expected_value:
                return CheckResult(
                    category="SSM",
                    resource_name=name,
                    check_type="parameter",
                    status=CheckStatus.PASS,
                    message="パラメータ値が一致しています",
                    expected=display_expected,
                    actual=display_actual,
                    details={
                        'type': param_type,
                        'version': param.get('Version'),
                    }
                )
            else:
                return CheckResult(
                    category="SSM",
                    resource_name=name,
                    check_type="parameter",
                    status=CheckStatus.FAIL,
                    message="パラメータ値が一致しません",
                    expected=display_expected,
                    actual=display_actual,
                    details={
                        'type': param_type,
                        'version': param.get('Version'),
                    }
                )
                
        except Exception as e:
            return CheckResult(
                category="SSM",
                resource_name=name,
                check_type="parameter",
                status=CheckStatus.ERROR,
                message=f"エラー: {str(e)}"
            )
    
    def check_parameters(self, expected_params: Dict[str, str]) -> List[CheckResult]:
        """複数のパラメータをチェック"""
        results = []
        for name, expected_value in expected_params.items():
            result = self.check_parameter(name, expected_value)
            results.append(result)
        return results
    
    def check_parameters_by_path(
        self,
        path: str,
        expected_params: Dict[str, str],
        recursive: bool = True
    ) -> List[CheckResult]:
        """パス配下のパラメータをチェック"""
        results = []
        
        try:
            paginator = self.client.get_paginator('get_parameters_by_path')
            actual_params = {}
            
            for page in paginator.paginate(
                Path=path,
                Recursive=recursive,
                WithDecryption=True
            ):
                for param in page.get('Parameters', []):
                    actual_params[param['Name']] = param['Value']
            
            for name, expected_value in expected_params.items():
                full_name = f"{path}/{name}" if not name.startswith(path) else name
                
                if full_name in actual_params:
                    actual_value = actual_params[full_name]
                    if actual_value == expected_value:
                        results.append(CheckResult(
                            category="SSM",
                            resource_name=full_name,
                            check_type="parameter",
                            status=CheckStatus.PASS,
                            message="パラメータ値が一致しています"
                        ))
                    else:
                        results.append(CheckResult(
                            category="SSM",
                            resource_name=full_name,
                            check_type="parameter",
                            status=CheckStatus.FAIL,
                            message="パラメータ値が一致しません",
                            expected=expected_value,
                            actual=actual_value
                        ))
                else:
                    results.append(CheckResult(
                        category="SSM",
                        resource_name=full_name,
                        check_type="parameter",
                        status=CheckStatus.FAIL,
                        message="パラメータが見つかりません",
                        expected=expected_value,
                        actual="NOT_FOUND"
                    ))
                    
        except Exception as e:
            results.append(CheckResult(
                category="SSM",
                resource_name=path,
                check_type="parameters_by_path",
                status=CheckStatus.ERROR,
                message=f"エラー: {str(e)}"
            ))
        
        return results
    
    def list_parameters_by_path(self, path: str, recursive: bool = True) -> List[Dict]:
        """パス配下のパラメータを一覧取得"""
        params = []
        
        try:
            paginator = self.client.get_paginator('get_parameters_by_path')
            
            for page in paginator.paginate(
                Path=path,
                Recursive=recursive,
                WithDecryption=False
            ):
                for param in page.get('Parameters', []):
                    params.append({
                        'name': param['Name'],
                        'type': param['Type'],
                        'version': param['Version'],
                        'last_modified': str(param.get('LastModifiedDate', '')),
                    })
        except Exception:
            pass
        
        return params
