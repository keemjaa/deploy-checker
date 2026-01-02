#!/usr/bin/env python3
"""
AWS リソース自動検出スクリプト
Lambda/ECSの全リソースを検出して設定ファイルのテンプレートを生成
"""

import boto3
import yaml
import argparse
import sys
from typing import Dict, List, Any


def discover_lambda_functions(prefix: str = "") -> List[Dict]:
    """Lambda関数を検出"""
    client = boto3.client('lambda')
    functions = []
    
    paginator = client.get_paginator('list_functions')
    
    for page in paginator.paginate():
        for func in page['Functions']:
            name = func['FunctionName']
            if prefix and not name.startswith(prefix):
                continue
            
            # 詳細情報を取得
            try:
                detail = client.get_function(FunctionName=name)
                env_vars = detail['Configuration'].get('Environment', {}).get('Variables', {})
                tags = detail.get('Tags', {})
            except Exception:
                env_vars = {}
                tags = {}
            
            functions.append({
                'name': name,
                'arn': func['FunctionArn'],
                'runtime': func['Runtime'],
                'handler': func['Handler'],
                'last_modified': func['LastModified'],
                'env_vars': env_vars,
                'tags': tags,
            })
    
    return functions


def discover_ecs_services(cluster_filter: List[str] = None) -> List[Dict]:
    """ECSサービスを検出"""
    client = boto3.client('ecs')
    elbv2_client = boto3.client('elbv2')
    services = []
    
    # クラスタ一覧を取得
    clusters_response = client.list_clusters()
    cluster_arns = clusters_response.get('clusterArns', [])
    
    for cluster_arn in cluster_arns:
        cluster_name = cluster_arn.split('/')[-1]
        
        if cluster_filter and cluster_name not in cluster_filter:
            continue
        
        # サービス一覧を取得
        paginator = client.get_paginator('list_services')
        for page in paginator.paginate(cluster=cluster_arn):
            service_arns = page.get('serviceArns', [])
            if not service_arns:
                continue
            
            # サービス詳細を取得
            svc_response = client.describe_services(
                cluster=cluster_arn,
                services=service_arns
            )
            
            for svc in svc_response.get('services', []):
                if svc.get('status') == 'INACTIVE':
                    continue
                
                service_info = {
                    'cluster': cluster_name,
                    'service': svc['serviceName'],
                    'arn': svc['serviceArn'],
                    'status': svc['status'],
                    'running_count': svc['runningCount'],
                    'desired_count': svc['desiredCount'],
                    'task_definition': svc['taskDefinition'],
                }
                
                # ロードバランサー情報
                load_balancers = svc.get('loadBalancers', [])
                if load_balancers:
                    lb = load_balancers[0]
                    tg_arn = lb.get('targetGroupArn')
                    if tg_arn:
                        try:
                            tg_response = elbv2_client.describe_target_groups(
                                TargetGroupArns=[tg_arn]
                            )
                            tg = tg_response['TargetGroups'][0]
                            service_info['alb'] = {
                                'target_group_arn': tg_arn,
                                'port': tg['Port'],
                                'health_check_path': tg.get('HealthCheckPath', '/'),
                            }
                        except Exception:
                            pass
                
                # タスク定義から詳細を取得
                try:
                    task_def_response = client.describe_task_definition(
                        taskDefinition=svc['taskDefinition']
                    )
                    task_def = task_def_response['taskDefinition']
                    
                    # EFS設定
                    for volume in task_def.get('volumes', []):
                        efs_config = volume.get('efsVolumeConfiguration')
                        if efs_config:
                            service_info['efs'] = {
                                'file_system_id': efs_config.get('fileSystemId'),
                                'mount_point': '/mnt/efs',  # コンテナ定義から取得する必要がある
                            }
                            ap_id = efs_config.get('authorizationConfig', {}).get('accessPointId')
                            if ap_id:
                                service_info['efs']['access_point_id'] = ap_id
                            break
                    
                    # 環境変数（最初のコンテナから）
                    containers = task_def.get('containerDefinitions', [])
                    if containers:
                        env_vars = {}
                        for env in containers[0].get('environment', []):
                            env_vars[env['name']] = env['value']
                        service_info['env_vars'] = env_vars
                        
                except Exception:
                    pass
                
                services.append(service_info)
    
    return services


def generate_resources_config(lambdas: List[Dict], ecs_services: List[Dict]) -> Dict:
    """リソース設定ファイルを生成"""
    config = {
        'lambdas': [],
        'ecs_services': [],
    }
    
    for func in lambdas:
        lambda_config = {
            'name': func['name'],
            'git_repo': '# TODO: リポジトリ名を設定',
            'git_branch': 'main',
            'jar_path': '# TODO: JARパスを設定',
        }
        
        # 環境変数があれば追加
        if func.get('env_vars'):
            lambda_config['expected_env'] = dict(func['env_vars'])
        
        config['lambdas'].append(lambda_config)
    
    for svc in ecs_services:
        ecs_config = {
            'cluster': svc['cluster'],
            'service': svc['service'],
            'git_repo': '# TODO: リポジトリ名を設定',
            'git_branch': 'main',
            'jar_path': '# TODO: JARパスを設定',
        }
        
        # ALB設定
        if 'alb' in svc:
            ecs_config['alb'] = svc['alb']
        
        # EFS設定
        if 'efs' in svc:
            ecs_config['efs'] = svc['efs']
        
        # 環境変数
        if svc.get('env_vars'):
            ecs_config['expected_env'] = dict(svc['env_vars'])
        
        config['ecs_services'].append(ecs_config)
    
    return config


def main():
    parser = argparse.ArgumentParser(
        description='AWS リソース自動検出ツール'
    )
    
    parser.add_argument('--lambda-prefix', default='', help='Lambda関数のプレフィックスフィルタ')
    parser.add_argument('--ecs-clusters', nargs='+', help='対象ECSクラスタ')
    parser.add_argument('--output', '-o', default='discovered_resources.yaml', help='出力ファイル')
    parser.add_argument('--verbose', '-v', action='store_true', help='詳細出力')
    
    args = parser.parse_args()
    
    print("=" * 60, file=sys.stderr)
    print("AWS リソース検出を開始します", file=sys.stderr)
    print("=" * 60, file=sys.stderr)
    
    # Lambda関数を検出
    print(f"\nLambda関数を検出中...", file=sys.stderr)
    lambdas = discover_lambda_functions(args.lambda_prefix)
    print(f"  検出された関数: {len(lambdas)}", file=sys.stderr)
    
    if args.verbose:
        for func in lambdas:
            print(f"    - {func['name']}", file=sys.stderr)
    
    # ECSサービスを検出
    print(f"\nECSサービスを検出中...", file=sys.stderr)
    ecs_services = discover_ecs_services(args.ecs_clusters)
    print(f"  検出されたサービス: {len(ecs_services)}", file=sys.stderr)
    
    if args.verbose:
        for svc in ecs_services:
            print(f"    - {svc['cluster']}/{svc['service']}", file=sys.stderr)
    
    # 設定ファイルを生成
    config = generate_resources_config(lambdas, ecs_services)
    
    # 出力
    with open(args.output, 'w', encoding='utf-8') as f:
        yaml.dump(config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
    
    print(f"\n設定ファイルを出力しました: {args.output}", file=sys.stderr)
    print("# TODO コメントの箇所を編集してください", file=sys.stderr)


if __name__ == "__main__":
    main()
