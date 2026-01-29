# Complaint Collector 設計書

## 1. システム概要

### 1.1 目的
SNS（Reddit等）から不満・課題・フラストレーションを自動収集し、ローカルLLMで分類・評価することで、ビジネス機会を発見するためのツール。

### 1.2 主要機能
| 機能 | 説明 |
|------|------|
| 収集 | Reddit APIから投稿を自動収集 |
| 分類 | Ollama (Llama3.1) で不満判定・カテゴリ分類・ビジネスポテンシャル評価 |
| エクスポート | CSV/JSON形式で出力（NotebookLM等で分析可能） |

### 1.3 技術スタック
| レイヤー | 技術 |
|----------|------|
| 言語 | Python 3.x |
| データベース | PostgreSQL 15 (Docker) |
| LLM | Ollama + Llama3.1:8b |
| 外部API | Reddit API (PRAW) |
| 構成管理 | Docker Compose, Makefile |

---

## 2. アーキテクチャ

### 2.1 システム構成図

```
┌─────────────────────────────────────────────────────────────────┐
│                        Complaint Collector                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐       │
│  │   Collector  │───▶│  Classifier  │───▶│   Exporter   │       │
│  │  (収集)      │    │  (分類)      │    │  (出力)      │       │
│  └──────┬───────┘    └──────┬───────┘    └──────┬───────┘       │
│         │                   │                   │               │
│         ▼                   ▼                   ▼               │
│  ┌──────────────────────────────────────────────────────┐       │
│  │                    PostgreSQL                         │       │
│  │  ┌────────┐ ┌────────┐ ┌────────┐ ┌───────────────┐  │       │
│  │  │platforms│ │sources │ │ posts  │ │classifications│  │       │
│  │  └────────┘ └────────┘ └────────┘ └───────────────┘  │       │
│  └──────────────────────────────────────────────────────┘       │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
         │                   │                   │
         ▼                   ▼                   ▼
   ┌──────────┐        ┌──────────┐        ┌──────────┐
   │  Reddit  │        │  Ollama  │        │ CSV/JSON │
   │   API    │        │  (LLM)   │        │  Files   │
   └──────────┘        └──────────┘        └──────────┘
```

### 2.2 処理フロー

```
┌─────────┐     ┌─────────┐     ┌─────────┐     ┌─────────┐
│  開始   │────▶│  収集   │────▶│  分類   │────▶│ 出力    │
└─────────┘     └────┬────┘     └────┬────┘     └────┬────┘
                     │               │               │
                     ▼               ▼               ▼
              Reddit APIから    未分類投稿を     CSV/JSONに
              投稿を取得        LLMで分析       エクスポート
              ↓                 ↓               ↓
              postsテーブルに   classificationsに  data/exports/
              保存              保存               に出力
```

---

## 3. データベース設計

### 3.1 ER図

```
┌─────────────────┐
│   platforms     │
├─────────────────┤
│ id (PK)         │
│ code            │◀──────────────────────────┐
│ name            │                           │
│ is_active       │                           │
└─────────────────┘                           │
        │                                     │
        │ 1:N                                 │
        ▼                                     │
┌─────────────────┐                           │
│    sources      │                           │
├─────────────────┤                           │
│ id (PK)         │                           │
│ platform_id(FK) │───────────────────────────┘
│ name            │◀────────────┐
│ description     │             │
│ is_active       │             │
│ created_at      │             │
└─────────────────┘             │
        │                       │
        │ 1:N                   │ N:1
        ▼                       │
┌─────────────────┐             │
│     posts       │             │
├─────────────────┤             │
│ id (PK)         │─────────────┘
│ platform_id(FK) │
│ external_id     │◀────────────┐
│ source_id (FK)  │             │
│ title           │             │
│ body            │             │
│ author          │             │
│ score           │             │
│ num_comments    │             │
│ url             │             │
│ created_utc     │             │
│ fetched_at      │             │
└─────────────────┘             │
        │                       │
        │ 1:1                   │
        ▼                       │
┌─────────────────┐             │
│ classifications │             │
├─────────────────┤             │
│ id (PK)         │             │
│ post_id (FK)    │─────────────┘
│ is_complaint    │
│ complaint_type  │───────────────────┐
│ pain_level      │                   │
│ solvability     │                   │
│ business_       │                   │
│   potential     │                   │
│ summary         │                   │
│ keywords[]      │                   │
│ raw_response    │                   │
│ classified_at   │                   │
└─────────────────┘                   │
                                      │
┌─────────────────┐                   │
│ complaint_types │◀──────────────────┘
├─────────────────┤   (参照のみ)
│ id (PK)         │
│ code            │
│ name            │
│ description     │
└─────────────────┘
```

### 3.2 テーブル詳細

#### platforms（プラットフォームマスタ）
| カラム | 型 | 説明 |
|--------|------|------|
| id | SERIAL | 主キー |
| code | VARCHAR(50) | プラットフォームコード（reddit, twitter等） |
| name | VARCHAR(100) | 表示名 |
| is_active | BOOLEAN | 有効フラグ |

#### sources（収集対象マスタ）
| カラム | 型 | 説明 |
|--------|------|------|
| id | SERIAL | 主キー |
| platform_id | INTEGER | プラットフォームFK |
| name | VARCHAR(100) | 収集対象名（サブレディット名等） |
| description | TEXT | 説明 |
| is_active | BOOLEAN | 有効フラグ |
| created_at | TIMESTAMPTZ | 作成日時 |

#### posts（投稿データ）
| カラム | 型 | 説明 |
|--------|------|------|
| id | SERIAL | 主キー |
| platform_id | INTEGER | プラットフォームFK |
| external_id | VARCHAR(50) | 外部ID（Reddit投稿ID等） |
| source_id | INTEGER | 収集対象FK |
| title | TEXT | タイトル |
| body | TEXT | 本文 |
| author | VARCHAR(100) | 投稿者 |
| score | INTEGER | スコア（upvote数） |
| num_comments | INTEGER | コメント数 |
| url | TEXT | 元URL |
| created_utc | TIMESTAMPTZ | 投稿日時 |
| fetched_at | TIMESTAMPTZ | 取得日時 |

#### classifications（分類結果）
| カラム | 型 | 説明 |
|--------|------|------|
| id | SERIAL | 主キー |
| post_id | INTEGER | 投稿FK |
| is_complaint | BOOLEAN | 不満かどうか |
| complaint_type | VARCHAR(50) | 不満カテゴリ |
| pain_level | INTEGER(1-5) | 痛みレベル（5=深刻） |
| solvability | INTEGER(1-5) | 解決可能性（5=容易） |
| business_potential | INTEGER(1-5) | ビジネスポテンシャル |
| summary | TEXT | 要約（日本語） |
| keywords | TEXT[] | キーワード配列 |
| raw_response | JSONB | LLM生レスポンス |
| classified_at | TIMESTAMPTZ | 分類日時 |

### 3.3 インデックス
| インデックス名 | 対象 | 用途 |
|---------------|------|------|
| idx_posts_platform_source | posts(platform_id, source_id) | 収集対象別検索 |
| idx_posts_created_utc | posts(created_utc) | 日時範囲検索 |
| idx_classifications_post_id | classifications(post_id) | 投稿との結合 |
| idx_classifications_complaint_type | classifications(complaint_type) | カテゴリ別集計 |
| idx_classifications_business_potential | classifications(business_potential) | ポテンシャル順ソート |

### 3.4 ビュー
#### v_high_potential_posts
高ビジネスポテンシャル（>=3）の投稿を表示するビュー。

---

## 4. コンポーネント設計

### 4.1 Collector（収集）

#### クラス構成
```
BaseCollector (ABC)
    │
    └── RedditCollector
```

#### BaseCollector
| メソッド | 説明 |
|----------|------|
| `__init__(platform_code)` | DB接続、プラットフォームID取得 |
| `get_active_sources()` | 有効な収集対象を取得 |
| `get_source_id(name)` | 収集対象IDを取得（なければ作成） |
| `post_exists(external_id)` | 投稿の重複チェック |
| `save_post(...)` | 投稿をDBに保存 |
| `collect()` | 抽象メソッド |

#### RedditCollector
| メソッド | 説明 |
|----------|------|
| `_create_reddit_client()` | PRAW認証クライアント生成 |
| `collect(source_name, limit)` | 指定サブレディットから収集 |
| `_collect_from_subreddit()` | hot/new/topから投稿取得 |
| `_save_submission()` | Reddit投稿をDB形式に変換して保存 |

### 4.2 Classifier（分類）

#### ComplaintClassifier
| メソッド | 説明 |
|----------|------|
| `get_unclassified_posts(limit)` | 未分類投稿を取得 |
| `classify_post(title, body)` | LLMで分類実行 |
| `_parse_llm_response()` | JSONレスポンスをパース・検証 |
| `save_classification()` | 分類結果をDBに保存 |
| `classify_all(limit)` | 一括分類 |

#### LLMプロンプト設計
```
入力: タイトル + 本文
出力: JSON
  - is_complaint: 不満かどうか
  - complaint_type: カテゴリ
  - pain_level: 痛みレベル (1-5)
  - solvability: 解決可能性 (1-5)
  - business_potential: ビジネスポテンシャル (1-5)
  - summary: 日本語要約
  - keywords: キーワード配列
```

### 4.3 Exporter（出力）

#### DataExporter
| メソッド | 説明 |
|----------|------|
| `get_classified_posts()` | 分類済み投稿を取得 |
| `export_csv()` | CSV形式で出力 |
| `export_json()` | JSON形式で出力（ポテンシャル別グループ化） |
| `print_summary()` | 統計サマリ表示 |

---

## 5. 分類カテゴリ

| コード | 名称 | 説明 | 例 |
|--------|------|------|-----|
| ux_problem | UX/UI問題 | 使いにくい、わかりにくい | 「設定画面が複雑すぎる」 |
| missing_feature | 機能不足 | 欲しい機能がない | 「APIがない」「連携できない」 |
| price_issue | 価格問題 | 高い、コスパが悪い | 「月額が高すぎる」 |
| reliability | 信頼性 | バグ、ダウンタイム | 「よく落ちる」「データが消えた」 |
| support | サポート | 対応が悪い、遅い | 「サポートが返事をくれない」 |
| integration | 連携 | 他ツールと繋がらない | 「Slackと連携できない」 |
| performance | パフォーマンス | 遅い、重い | 「読み込みが遅い」 |
| other | その他 | 上記以外 | - |

---

## 6. 出力フォーマット

### 6.1 CSV（NotebookLM用）
```csv
id,source_name,title,summary,complaint_type,pain_level,solvability,business_potential,keywords,score,num_comments,url,created_utc
```

### 6.2 JSON（詳細分析用）
```json
{
  "exported_at": "ISO8601",
  "total_posts": 150,
  "summary": {
    "high_potential_count": 23,
    "medium_potential_count": 45,
    "low_potential_count": 82,
    "by_type": {"ux_problem": 45, ...},
    "by_source": {"startups": 30, ...}
  },
  "high_potential": [...],
  "medium_potential": [...],
  "low_potential": [...]
}
```

---

## 7. 拡張性設計

### 7.1 新プラットフォーム追加
1. `platforms`テーブルにレコード追加
2. `BaseCollector`を継承した新Collectorクラス作成
3. `scripts/collectors/`に配置

### 7.2 対応予定プラットフォーム
- [ ] Twitter/X
- [ ] ProductHunt
- [ ] Hacker News

### 7.3 分類カテゴリ追加
1. `complaint_types`テーブルにレコード追加
2. `VALID_COMPLAINT_TYPES`定数に追加
3. LLMプロンプトを更新

---

## 8. ディレクトリ構成

```
complaint-collector/
├── docs/
│   └── DESIGN.md           # 本設計書
├── scripts/
│   ├── __init__.py
│   ├── collectors/
│   │   ├── __init__.py
│   │   ├── base.py         # 基底Collectorクラス
│   │   └── reddit.py       # Reddit Collector
│   ├── classify_complaints.py  # LLM分類
│   └── export_data.py      # エクスポート
├── backend/
│   └── migrations/
│       └── 001_initial.sql # DBスキーマ
├── data/
│   └── exports/            # 出力ファイル
├── logs/                   # ログファイル
├── docker-compose.yml      # PostgreSQL定義
├── Makefile               # タスクランナー
├── requirements.txt       # Python依存
├── .env.example          # 環境変数テンプレート
└── README.md             # 使い方
```

---

## 9. 環境変数

| 変数名 | 説明 | デフォルト |
|--------|------|-----------|
| REDDIT_CLIENT_ID | Reddit API Client ID | - |
| REDDIT_CLIENT_SECRET | Reddit API Client Secret | - |
| REDDIT_USER_AGENT | Reddit User Agent | complaint-collector/1.0 |
| DB_HOST | PostgreSQLホスト | localhost |
| DB_PORT | PostgreSQLポート | 5433 |
| DB_NAME | データベース名 | complaint_collector |
| DB_USER | DBユーザー | collector |
| DB_PASSWORD | DBパスワード | collector123 |
| OLLAMA_HOST | OllamaホストURL | http://localhost:11434 |
| OLLAMA_MODEL | 使用モデル | llama3.1:8b |

---

## 10. Makefileコマンド一覧

| コマンド | 説明 |
|----------|------|
| `make setup` | 仮想環境作成・依存インストール |
| `make db` | PostgreSQL起動 |
| `make db-stop` | PostgreSQL停止 |
| `make migrate` | DBマイグレーション実行 |
| `make db-shell` | psqlで接続 |
| `make db-reset` | DB初期化（データ削除） |
| `make collect` | 全サブレディットから収集 |
| `make collect-sub SUB=xxx` | 指定サブレディットから収集 |
| `make classify` | 未分類を全て分類 |
| `make classify-limit LIMIT=n` | n件のみ分類 |
| `make export-csv` | CSV出力 |
| `make export-json` | JSON出力 |
| `make export-all` | CSV・JSON両方出力 |
| `make run` | 収集→分類→CSV出力を一括実行 |
| `make stats` | 統計表示 |
| `make clean` | venv・キャッシュ削除 |
