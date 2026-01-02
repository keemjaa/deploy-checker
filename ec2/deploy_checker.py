#!/usr/bin/env python3
"""
AWS デプロイチェックツール - メインエントリーポイント
Lambda/ECSのデプロイ状況を総合的にチェック
"""

import argparse
import sys
import yaml
import json
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field, asdict
from enum import Enum

# チェッカーモジュールのインポート
from checkers.lambda_checker import LambdaChecker
from checkers.ecs_checker import ECSChecker
from checkers.alb_checker import ALBChecker
from checkers.efs_checker import EFSChecker
from checkers.parameter_store_checker import ParameterStoreChecker
from checkers.env_checker import EnvChecker

# レポーターのインポート
from reporters.console_reporter import ConsoleReporter
from reporters.json_reporter import JsonReporter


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


@dataclass
class CheckReport:
    """チェックレポート全体"""
    timestamp: str
    total_checks: int
    passed: int
    failed: int
    warnings: int
    skipped: int
    errors: int
    results: List[CheckResult] = field(default_factory=list)
    
    def add_result(self, result: CheckResult):
        self.results.append(result)
        self.total_checks += 1
        if result.status == CheckStatus.PASS:
            self.passed += 1
        elif result.status == CheckStatus.FAIL:
            self.failed += 1
        elif result.status == CheckStatus.WARN:
            self.warnings += 1
        elif result.status == CheckStatus.SKIP:
            self.skipped += 1
        elif result.status == CheckStatus.ERROR:
            self.errors += 1


class DeployChecker:
    """メインのデプロイチェッカークラス"""
    
    def __init__(self, check_config: Dict, resources_config: Dict, git_info: Optional[Dict] = None):
        self.check_config = check_config
        self.resources_config = resources_config
        self.git_info = git_info or {}
        self.report = CheckReport(
            timestamp=datetime.now().isoformat(),
            total_checks=0,
            passed=0,
            failed=0,
            warnings=0,
            skipped=0,
            errors=0
        )
        
        # チェッカーの初期化
        self.lambda_checker = LambdaChecker()
        self.ecs_checker = ECSChecker()
        self.alb_checker = ALBChecker()
        self.efs_checker = EFSChecker()
        self.ssm_checker = ParameterStoreChecker()
        self.env_checker = EnvChecker()
        
        # オプション
        self.verbose = check_config.get('options', {}).get('verbose', True)
        self.fail_fast = check_config.get('options', {}).get('fail_fast', False)
    
    def log(self, message: str, level: str = "INFO"):
        """ログ出力"""
        if self.verbose or level in ["ERROR", "WARN"]:
            timestamp = datetime.now().strftime("%H:%M:%S")
            print(f"[{timestamp}] [{level}] {message}", file=sys.stderr)
    
    def should_check(self, check_name: str) -> bool:
        """指定されたチェックを実行すべきか判定"""
        checks = self.check_config.get('checks', {})
        return checks.get(check_name, True)
    
    def run_all_checks(self) -> CheckReport:
        """全てのチェックを実行"""
        self.log("デプロイチェックを開始します")
        
        try:
            # Lambda チェック
            if self.resources_config.get('lambdas'):
                self._check_lambdas()
            
            # ECS チェック
            if self.resources_config.get('ecs_services'):
                self._check_ecs_services()
            
        except Exception as e:
            self.log(f"チェック中にエラーが発生: {e}", "ERROR")
            self.report.add_result(CheckResult(
                category="System",
                resource_name="DeployChecker",
                check_type="execution",
                status=CheckStatus.ERROR,
                message=str(e)
            ))
        
        self.log(f"チェック完了: {self.report.passed} passed, {self.report.failed} failed, {self.report.warnings} warnings")
        return self.report
    
    def _check_lambdas(self):
        """Lambda関数のチェック"""
        self.log("Lambda関数のチェックを開始")
        
        lambdas = self.resources_config.get('lambdas', [])
        filters = self.check_config.get('filters', {})
        prefix = filters.get('lambda_prefix', '')
        
        for lambda_config in lambdas:
            name = lambda_config['name']
            
            # プレフィックスフィルタ
            if prefix and not name.startswith(prefix):
                self.log(f"スキップ: {name} (プレフィックスが一致しない)")
                continue
            
            self.log(f"チェック中: Lambda/{name}")
            
            # リソース存在確認
            if self.should_check('resources'):
                result = self.lambda_checker.check_exists(name)
                self.report.add_result(result)
                if result.status == CheckStatus.FAIL and self.fail_fast:
                    return
            
            # バージョン確認
            if self.should_check('version'):
                git_repo = lambda_config.get('git_repo')
                if git_repo and git_repo in self.git_info.get('repositories', {}):
                    git_data = self.git_info['repositories'][git_repo]
                    result = self.lambda_checker.check_version(name, git_data, lambda_config)
                    self.report.add_result(result)
                else:
                    self.report.add_result(CheckResult(
                        category="Lambda",
                        resource_name=name,
                        check_type="version",
                        status=CheckStatus.SKIP,
                        message="Git情報が見つかりません"
                    ))
            
            # 環境変数確認
            if self.should_check('env'):
                expected_env = lambda_config.get('expected_env', {})
                if expected_env:
                    results = self.env_checker.check_lambda_env(name, expected_env)
                    for result in results:
                        self.report.add_result(result)
            
            # パラメータストア確認
            if self.should_check('ssm'):
                expected_params = lambda_config.get('expected_ssm_params', {})
                if expected_params:
                    results = self.ssm_checker.check_parameters(expected_params)
                    for result in results:
                        result.resource_name = f"{name}/{result.resource_name}"
                        self.report.add_result(result)
    
    def _check_ecs_services(self):
        """ECSサービスのチェック"""
        self.log("ECSサービスのチェックを開始")
        
        services = self.resources_config.get('ecs_services', [])
        filters = self.check_config.get('filters', {})
        allowed_clusters = filters.get('ecs_clusters', [])
        
        for svc_config in services:
            cluster = svc_config['cluster']
            service = svc_config['service']
            resource_id = f"{cluster}/{service}"
            
            # クラスタフィルタ
            if allowed_clusters and cluster not in allowed_clusters:
                self.log(f"スキップ: {resource_id} (クラスタが対象外)")
                continue
            
            self.log(f"チェック中: ECS/{resource_id}")
            
            # リソース存在確認
            if self.should_check('resources'):
                result = self.ecs_checker.check_exists(cluster, service)
                self.report.add_result(result)
                if result.status == CheckStatus.FAIL and self.fail_fast:
                    return
            
            # バージョン確認
            if self.should_check('version'):
                git_repo = svc_config.get('git_repo')
                if git_repo and git_repo in self.git_info.get('repositories', {}):
                    git_data = self.git_info['repositories'][git_repo]
                    result = self.ecs_checker.check_version(cluster, service, git_data, svc_config)
                    self.report.add_result(result)
                else:
                    self.report.add_result(CheckResult(
                        category="ECS",
                        resource_name=resource_id,
                        check_type="version",
                        status=CheckStatus.SKIP,
                        message="Git情報が見つかりません"
                    ))
            
            # ALB/ターゲットグループ確認
            if self.should_check('alb') and 'alb' in svc_config:
                alb_config = svc_config['alb']
                results = self.alb_checker.check_target_group(
                    target_group_arn=alb_config.get('target_group_arn'),
                    expected_port=alb_config.get('port'),
                    expected_health_check_path=alb_config.get('health_check_path'),
                    cluster=cluster,
                    service=service
                )
                for result in results:
                    self.report.add_result(result)
            
            # EFS確認
            if self.should_check('efs') and 'efs' in svc_config:
                efs_config = svc_config['efs']
                results = self.efs_checker.check_efs_mount(
                    cluster=cluster,
                    service=service,
                    expected_file_system_id=efs_config.get('file_system_id'),
                    expected_mount_point=efs_config.get('mount_point'),
                    expected_access_point_id=efs_config.get('access_point_id')
                )
                for result in results:
                    self.report.add_result(result)
            
            # 環境変数確認
            if self.should_check('env'):
                expected_env = svc_config.get('expected_env', {})
                if expected_env:
                    results = self.env_checker.check_ecs_env(cluster, service, expected_env)
                    for result in results:
                        self.report.add_result(result)
            
            # パラメータストア確認
            if self.should_check('ssm'):
                expected_params = svc_config.get('expected_ssm_params', {})
                if expected_params:
                    results = self.ssm_checker.check_parameters(expected_params)
                    for result in results:
                        result.resource_name = f"{resource_id}/{result.resource_name}"
                        self.report.add_result(result)


def load_yaml_file(filepath: str) -> Dict:
    """YAMLファイルを読み込む"""
    with open(filepath, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f) or {}


def main():
    parser = argparse.ArgumentParser(
        description='AWS デプロイチェックツール',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用例:
  # 全チェック実行
  python deploy_checker.py --config check_config.yaml --resources resources.yaml

  # 特定のチェックのみ実行
  python deploy_checker.py --resources resources.yaml --check-resources --check-env

  # JSON形式で出力
  python deploy_checker.py --config check_config.yaml --resources resources.yaml --output json
        """
    )
    
    # 設定ファイル
    parser.add_argument('--config', '-c', help='チェック設定ファイル (YAML)')
    parser.add_argument('--resources', '-r', required=True, help='リソース定義ファイル (YAML)')
    parser.add_argument('--git-info', '-g', help='Git情報ファイル (YAML)')
    
    # 個別チェック指定
    parser.add_argument('--check-resources', action='store_true', help='リソース存在確認')
    parser.add_argument('--check-version', action='store_true', help='バージョン確認')
    parser.add_argument('--check-alb', action='store_true', help='ALB設定確認')
    parser.add_argument('--check-efs', action='store_true', help='EFS設定確認')
    parser.add_argument('--check-ssm', action='store_true', help='パラメータストア確認')
    parser.add_argument('--check-env', action='store_true', help='環境変数確認')
    
    # フィルタ
    parser.add_argument('--lambda-prefix', help='Lambda関数のプレフィックスフィルタ')
    parser.add_argument('--ecs-clusters', nargs='+', help='対象ECSクラスタ')
    
    # オプション
    parser.add_argument('--output', '-o', choices=['console', 'json', 'html'], default='console', help='出力形式')
    parser.add_argument('--output-file', '-f', help='出力ファイル (指定しない場合は標準出力)')
    parser.add_argument('--verbose', '-v', action='store_true', help='詳細出力')
    parser.add_argument('--fail-fast', action='store_true', help='最初のエラーで停止')
    
    args = parser.parse_args()
    
    # 設定の読み込みとマージ
    if args.config:
        check_config = load_yaml_file(args.config)
    else:
        check_config = {'checks': {}, 'filters': {}, 'options': {}}
    
    # コマンドライン引数で上書き
    if any([args.check_resources, args.check_version, args.check_alb, 
            args.check_efs, args.check_ssm, args.check_env]):
        check_config['checks'] = {
            'resources': args.check_resources,
            'version': args.check_version,
            'alb': args.check_alb,
            'efs': args.check_efs,
            'ssm': args.check_ssm,
            'env': args.check_env,
        }
    else:
        # デフォルトは全て有効
        check_config['checks'] = check_config.get('checks', {
            'resources': True,
            'version': True,
            'alb': True,
            'efs': True,
            'ssm': True,
            'env': True,
        })
    
    if args.lambda_prefix:
        check_config.setdefault('filters', {})['lambda_prefix'] = args.lambda_prefix
    if args.ecs_clusters:
        check_config.setdefault('filters', {})['ecs_clusters'] = args.ecs_clusters
    
    check_config.setdefault('options', {})
    check_config['options']['verbose'] = args.verbose or check_config['options'].get('verbose', False)
    check_config['options']['fail_fast'] = args.fail_fast or check_config['options'].get('fail_fast', False)
    check_config['options']['output_format'] = args.output
    
    # リソース設定の読み込み
    resources_config = load_yaml_file(args.resources)
    
    # Git情報の読み込み
    git_info = None
    if args.git_info:
        git_info = load_yaml_file(args.git_info)
    
    # チェッカーの実行
    checker = DeployChecker(check_config, resources_config, git_info)
    report = checker.run_all_checks()
    
    # レポート出力
    if args.output == 'json':
        reporter = JsonReporter()
    else:
        reporter = ConsoleReporter()
    
    output = reporter.generate(report)
    
    if args.output_file:
        with open(args.output_file, 'w', encoding='utf-8') as f:
            f.write(output)
        print(f"レポートを出力しました: {args.output_file}", file=sys.stderr)
    else:
        print(output)
    
    # 終了コード
    if report.failed > 0 or report.errors > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
