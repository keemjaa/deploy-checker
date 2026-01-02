# AWS デプロイチェックツール

Git管理されているJavaプログラム（JARファイル）がAWS Lambda/ECSに正しくデプロイされているかを確認するツールです。

## 構成

```
deploy-checker/
├── launcher.bat              # Windowsメインランチャー
├── local/                    # ローカルPC用スクリプト (Windows)
│   ├── collect_git_info.bat  # Git情報収集スクリプト
│   ├── collect_and_transfer.bat  # 収集＆EC2転送
│   ├── generate_config.bat   # 設定生成ツール起動
│   └── generate_config.py    # チェック設定生成ツール
├── ec2/                      # EC2用スクリプト (Linux)
│   ├── deploy_checker.py     # メインチェックツール
│   ├── discover_resources.py # リソース自動検出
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
│   ├── check_config.yaml.sample  # チェック設定（サンプル）
│   └── resources.yaml.sample     # リソース定義（サンプル）
├── quickstart.sh             # EC2用クイックスタート
└── README.md
```

## セットアップ

### ローカルPC (Windows)

```cmd
REM Pythonがインストールされていること
pip install pyyaml
```

### EC2 (Linux)

```bash
cd deploy-checker
./quickstart.sh setup
# または
pip install boto3 pyyaml tabulate
```

## 使用方法

### 1. Git情報の収集（ローカルPC - Windows）

**対話形式メニュー:**
```cmd
launcher.bat
```

**コマンドライン:**
```cmd
REM 単一リポジトリ
local\collect_git_info.bat C:\projects\my-java-app > git_info.yaml

REM 複数リポジトリ
local\collect_git_info.bat C:\projects\repo1 C:\projects\repo2 > git_info.yaml

REM ディレクトリ内の全リポジトリ
local\collect_git_info.bat C:\projects > git_info.yaml
```

### 2. EC2への転送（ローカルPC - Windows）

**自動転送:**
```cmd
REM Git情報収集とEC2転送を一括実行
local\collect_and_transfer.bat C:\projects ec2-user@10.0.0.100

REM リモートパス指定
local\collect_and_transfer.bat C:\projects ec2-user@10.0.0.100 /home/ec2-user/deploy-checker/config
```

**手動転送:**
```cmd
REM Git情報を収集
local\collect_git_info.bat C:\projects > git_info.yaml

REM SCPで転送
scp git_info.yaml ec2-user@10.0.0.100:/home/ec2-user/deploy-checker/config/
scp config\resources.yaml ec2-user@10.0.0.100:/home/ec2-user/deploy-checker/config/
```

### 3. リソース自動検出（EC2 - 初回のみ）

```bash
cd deploy-checker
python ec2/discover_resources.py --output config/resources.yaml --verbose
# 生成された resources.yaml の git_repo と jar_path を編集
```

### 4. チェック実行（EC2）

```bash
cd deploy-checker

# 全チェック実行
python ec2/deploy_checker.py \
  --resources config/resources.yaml \
  --git-info config/git_info.yaml

# 設定ファイル使用
python ec2/deploy_checker.py \
  --config config/check_config.yaml \
  --resources config/resources.yaml \
  --git-info config/git_info.yaml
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

### チェック項目の選択実行

```bash
# 特定のチェックのみ実行
python ec2/deploy_checker.py --resources config/resources.yaml \
  --check-resources --check-alb --check-env

# バージョンチェック以外を実行（Git情報なしで実行可能）
python ec2/deploy_checker.py --resources config/resources.yaml \
  --check-resources --check-alb --check-efs --check-ssm --check-env
```

### フィルタオプション

```bash
# Lambdaプレフィックスでフィルタ
python ec2/deploy_checker.py --resources config/resources.yaml \
  --lambda-prefix "prod-"

# 特定のECSクラスタのみ
python ec2/deploy_checker.py --resources config/resources.yaml \
  --ecs-clusters production-cluster staging-cluster
```

### 出力オプション

```bash
# JSON形式で出力
python ec2/deploy_checker.py --resources config/resources.yaml \
  --output json

# ファイルに出力
python ec2/deploy_checker.py --resources config/resources.yaml \
  --output json --output-file report.json

# 詳細出力
python ec2/deploy_checker.py --resources config/resources.yaml \
  --verbose
```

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
