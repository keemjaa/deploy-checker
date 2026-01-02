# AWS デプロイチェックツール

Git管理されているJavaプログラム（JARファイル）がAWS Lambda/ECSに正しくデプロイされているかを確認するツールです。

## 構成

```
deploy-checker/
├── local/                    # ローカルPC用スクリプト
│   ├── collect_git_info.sh   # Git情報収集スクリプト
│   └── generate_config.py    # チェック設定生成ツール
├── ec2/                      # EC2用スクリプト
│   ├── deploy_checker.py     # メインチェックツール
│   ├── checkers/             # 個別チェッカーモジュール
│   │   ├── __init__.py
│   │   ├── lambda_checker.py
│   │   ├── ecs_checker.py
│   │   ├── alb_checker.py
│   │   ├── efs_checker.py
│   │   ├── parameter_store_checker.py
│   │   └── env_checker.py
│   └── reporters/            # レポート出力モジュール
│       ├── __init__.py
│       ├── console_reporter.py
│       └── json_reporter.py
├── config/                   # 設定ファイル
│   ├── check_config.yaml     # チェック設定（サンプル）
│   └── resources.yaml        # リソース定義（サンプル）
└── README.md
```

## セットアップ

### ローカルPC

```bash
cd local
pip install pyyaml
```

### EC2

```bash
cd ec2
pip install boto3 pyyaml tabulate
```

## 使用方法

### 1. Git情報の収集（ローカルPC）

```bash
cd local
./collect_git_info.sh /path/to/your/repos > ../config/git_info.yaml
```

### 2. チェック設定の作成

`config/check_config.yaml` を編集して、チェック項目を設定します。

### 3. チェック実行（EC2）

```bash
cd ec2
python deploy_checker.py --config ../config/check_config.yaml --resources ../config/resources.yaml
```

## チェック項目

| カテゴリ | チェック内容 | パラメータ |
|---------|-------------|-----------|
| リソース存在確認 | Lambda/ECS/ALBなどの存在 | `--check-resources` |
| バージョン確認 | デプロイ済みコードとGitの一致 | `--check-version` |
| ALB設定確認 | ポート番号、ヘルスチェック | `--check-alb` |
| EFS設定確認 | マウントポイント、アクセスポイント | `--check-efs` |
| パラメータストア確認 | 設定値の一致 | `--check-ssm` |
| 環境変数確認 | Lambda/ECS環境変数 | `--check-env` |

## 設定ファイル例

### resources.yaml

```yaml
lambdas:
  - name: my-lambda-function
    git_repo: /path/to/repo
    git_branch: main
    jar_path: target/my-lambda.jar
    expected_env:
      STAGE: production
      DB_HOST: mydb.example.com

ecs_services:
  - cluster: my-cluster
    service: my-service
    git_repo: /path/to/repo
    git_branch: main
    jar_path: target/my-app.jar
    alb:
      target_group_arn: arn:aws:elasticloadbalancing:...
      port: 8080
      health_check_path: /health
    efs:
      file_system_id: fs-12345678
      mount_point: /mnt/data
    expected_env:
      STAGE: production
```

### check_config.yaml

```yaml
checks:
  resources: true
  version: true
  alb: true
  efs: true
  ssm: true
  env: true

filters:
  lambda_prefix: ""        # 特定のプレフィックスでフィルタ
  ecs_clusters: []         # 特定のクラスタのみ（空=全て）
  
options:
  fail_fast: false         # 最初のエラーで停止するか
  verbose: true            # 詳細出力
  output_format: console   # console / json / html
```
