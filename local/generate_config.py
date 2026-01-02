#!/usr/bin/env python3
"""
チェック設定ファイル生成ツール
対話形式でリソース定義とチェック設定を生成
"""

import yaml
import os
import sys
from typing import Dict, List, Any

def get_input(prompt: str, default: str = "") -> str:
    """ユーザー入力を取得"""
    if default:
        result = input(f"{prompt} [{default}]: ").strip()
        return result if result else default
    return input(f"{prompt}: ").strip()

def get_yes_no(prompt: str, default: bool = True) -> bool:
    """Yes/No入力を取得"""
    default_str = "Y/n" if default else "y/N"
    result = input(f"{prompt} [{default_str}]: ").strip().lower()
    if not result:
        return default
    return result in ['y', 'yes']

def get_list_input(prompt: str) -> List[str]:
    """カンマ区切りのリスト入力を取得"""
    result = input(f"{prompt} (カンマ区切り): ").strip()
    if not result:
        return []
    return [item.strip() for item in result.split(',')]

def generate_lambda_config() -> Dict[str, Any]:
    """Lambda設定を対話形式で生成"""
    print("\n=== Lambda関数の設定 ===")
    
    lambdas = []
    while True:
        if not get_yes_no("Lambda関数を追加しますか？", default=len(lambdas) == 0):
            break
        
        lambda_config = {
            'name': get_input("Lambda関数名"),
            'git_repo': get_input("Gitリポジトリ名"),
            'git_branch': get_input("ブランチ名", "main"),
            'jar_path': get_input("JARファイルパス (例: target/my-lambda.jar)"),
        }
        
        # 環境変数
        if get_yes_no("環境変数をチェックしますか？"):
            env_vars = {}
            print("環境変数を入力 (空でEnter で終了)")
            while True:
                key = get_input("  キー")
                if not key:
                    break
                value = get_input(f"  {key}の値")
                env_vars[key] = value
            if env_vars:
                lambda_config['expected_env'] = env_vars
        
        # パラメータストア
        if get_yes_no("パラメータストアをチェックしますか？"):
            params = {}
            print("パラメータを入力 (空でEnter で終了)")
            while True:
                key = get_input("  パラメータ名 (例: /myapp/db/host)")
                if not key:
                    break
                value = get_input(f"  {key}の期待値")
                params[key] = value
            if params:
                lambda_config['expected_ssm_params'] = params
        
        lambdas.append(lambda_config)
    
    return lambdas

def generate_ecs_config() -> List[Dict[str, Any]]:
    """ECS設定を対話形式で生成"""
    print("\n=== ECSサービスの設定 ===")
    
    services = []
    while True:
        if not get_yes_no("ECSサービスを追加しますか？", default=len(services) == 0):
            break
        
        service_config = {
            'cluster': get_input("クラスタ名"),
            'service': get_input("サービス名"),
            'git_repo': get_input("Gitリポジトリ名"),
            'git_branch': get_input("ブランチ名", "main"),
            'jar_path': get_input("JARファイルパス"),
        }
        
        # ALB設定
        if get_yes_no("ALB/ターゲットグループをチェックしますか？"):
            service_config['alb'] = {
                'target_group_arn': get_input("ターゲットグループARN"),
                'port': int(get_input("ポート番号", "8080")),
                'health_check_path': get_input("ヘルスチェックパス", "/health"),
            }
        
        # EFS設定
        if get_yes_no("EFSをチェックしますか？"):
            service_config['efs'] = {
                'file_system_id': get_input("EFSファイルシステムID (例: fs-12345678)"),
                'mount_point': get_input("マウントポイント", "/mnt/data"),
            }
            access_point = get_input("アクセスポイントID (省略可)")
            if access_point:
                service_config['efs']['access_point_id'] = access_point
        
        # 環境変数
        if get_yes_no("環境変数をチェックしますか？"):
            env_vars = {}
            print("環境変数を入力 (空でEnter で終了)")
            while True:
                key = get_input("  キー")
                if not key:
                    break
                value = get_input(f"  {key}の値")
                env_vars[key] = value
            if env_vars:
                service_config['expected_env'] = env_vars
        
        # パラメータストア
        if get_yes_no("パラメータストアをチェックしますか？"):
            params = {}
            print("パラメータを入力 (空でEnter で終了)")
            while True:
                key = get_input("  パラメータ名")
                if not key:
                    break
                value = get_input(f"  {key}の期待値")
                params[key] = value
            if params:
                service_config['expected_ssm_params'] = params
        
        services.append(service_config)
    
    return services

def generate_check_config() -> Dict[str, Any]:
    """チェック設定を対話形式で生成"""
    print("\n=== チェック設定 ===")
    
    return {
        'checks': {
            'resources': get_yes_no("リソース存在確認を行いますか？"),
            'version': get_yes_no("バージョン確認を行いますか？"),
            'alb': get_yes_no("ALB設定確認を行いますか？"),
            'efs': get_yes_no("EFS設定確認を行いますか？"),
            'ssm': get_yes_no("パラメータストア確認を行いますか？"),
            'env': get_yes_no("環境変数確認を行いますか？"),
        },
        'filters': {
            'lambda_prefix': get_input("Lambda関数のプレフィックスフィルタ (空=全て)", ""),
            'ecs_clusters': get_list_input("対象ECSクラスタ (空=全て)"),
        },
        'options': {
            'fail_fast': get_yes_no("最初のエラーで停止しますか？", False),
            'verbose': get_yes_no("詳細出力を行いますか？"),
            'output_format': get_input("出力形式 (console/json/html)", "console"),
        }
    }

def main():
    print("=" * 60)
    print("AWS デプロイチェック設定生成ツール")
    print("=" * 60)
    
    # リソース設定
    resources = {
        'lambdas': generate_lambda_config(),
        'ecs_services': generate_ecs_config(),
    }
    
    # チェック設定
    check_config = generate_check_config()
    
    # 出力先
    print("\n=== ファイル出力 ===")
    output_dir = get_input("出力ディレクトリ", "../config")
    
    os.makedirs(output_dir, exist_ok=True)
    
    # リソース設定ファイル出力
    resources_file = os.path.join(output_dir, "resources.yaml")
    with open(resources_file, 'w', encoding='utf-8') as f:
        yaml.dump(resources, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
    print(f"リソース設定を保存しました: {resources_file}")
    
    # チェック設定ファイル出力
    check_file = os.path.join(output_dir, "check_config.yaml")
    with open(check_file, 'w', encoding='utf-8') as f:
        yaml.dump(check_config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
    print(f"チェック設定を保存しました: {check_file}")
    
    print("\n設定ファイルの生成が完了しました！")
    print("EC2で以下のコマンドを実行してチェックを開始できます:")
    print(f"  python deploy_checker.py --config {check_file} --resources {resources_file}")

if __name__ == "__main__":
    main()
