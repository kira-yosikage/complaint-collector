# Complaint Collector

Redditから不満・課題を自動収集し、ローカルLLMで分類、NotebookLM用にエクスポートするツール。

## 機能

- Redditの複数サブレディットから投稿を自動収集
- Ollama (Llama3.1) で「不満かどうか」「ビジネス機会」を分類
- CSV/JSON形式でエクスポート（NotebookLMで分析可能）

## セットアップ

### 1. 仮想環境の作成

```bash
cd complaint-collector
make setup
source venv/bin/activate
```

### 2. 環境変数の設定

```bash
cp .env.example .env
```

`.env` を編集してReddit API認証情報を設定:

```env
REDDIT_CLIENT_ID=your_client_id
REDDIT_CLIENT_SECRET=your_client_secret
REDDIT_USER_AGENT=complaint-collector/1.0
```

### Reddit APIの取得方法

1. https://www.reddit.com/prefs/apps にアクセス
2. 「create another app...」をクリック
3. 以下を入力:
   - name: `complaint-collector`
   - type: `script` を選択
   - redirect uri: `http://localhost:8080`
4. 作成後、`client_id`（アプリ名の下の文字列）と`client_secret`をコピー

### 3. データベースの起動

```bash
make db        # PostgreSQL起動
make migrate   # テーブル作成
```

### 4. Ollamaの起動

```bash
ollama serve  # 別ターミナルで
ollama pull llama3.1:8b  # 初回のみ
```

## 使い方

### 全パイプライン実行

```bash
make run  # 収集 → 分類 → CSV出力
```

### 個別実行

```bash
# 収集
make collect                    # 全サブレディットから収集
make collect-sub SUB=startups   # 特定サブレディットのみ

# 分類
make classify                   # 未分類を全て処理
make classify-limit LIMIT=50    # 50件のみ処理

# エクスポート
make export-csv                 # CSV出力
make export-json                # JSON出力
make export-all                 # 両方出力
```

### 統計確認

```bash
make stats    # 収集・分類状況を確認
```

## 対象サブレディット（初期設定）

| サブレディット | 説明 |
|---------------|------|
| r/startups | 起業家の課題 |
| r/SaaS | SaaS利用者の不満 |
| r/Entrepreneur | ビジネス課題 |
| r/smallbusiness | 中小企業の課題 |
| r/webdev | 開発者の不満 |
| r/productivity | 生産性ツールの不満 |

## 分類カテゴリ

| コード | 名前 | 説明 |
|--------|------|------|
| ux_problem | UX/UI問題 | 使いにくい、わかりにくい |
| missing_feature | 機能不足 | 欲しい機能がない |
| price_issue | 価格問題 | 高すぎる、コスパが悪い |
| reliability | 信頼性 | バグ、ダウンタイム |
| support | サポート | 対応が悪い、遅い |
| integration | 連携 | 他ツールと連携できない |
| performance | パフォーマンス | 遅い、重い |
| other | その他 | その他の不満 |

## 出力形式

### CSV（NotebookLM用）

```csv
id,source_name,title,summary,complaint_type,pain_level,solvability,business_potential,keywords,score,num_comments,url,created_utc
1,startups,"Why is X so hard?","Xの設定が複雑",ux_problem,4,5,5,"設定,複雑",150,45,https://...,2026-01-24T...
```

### JSON（詳細分析用）

```json
{
  "exported_at": "2026-01-24T12:00:00",
  "total_posts": 150,
  "summary": {
    "high_potential_count": 23,
    "by_type": {"ux_problem": 45, "missing_feature": 30}
  },
  "high_potential": [...],
  "medium_potential": [...],
  "low_potential": [...]
}
```

## データベース

```bash
make db-shell  # psqlで接続

# よく使うクエリ
SELECT * FROM v_high_potential_posts LIMIT 10;  # 高ポテンシャル一覧
```

## ディレクトリ構成

```
complaint-collector/
├── scripts/
│   ├── collectors/
│   │   ├── base.py            # 共通基底クラス
│   │   └── reddit.py          # Reddit収集
│   ├── classify_complaints.py # LLM分類
│   └── export_data.py         # エクスポート
├── backend/
│   └── migrations/
│       └── 001_initial.sql    # DBスキーマ
├── data/
│   └── exports/               # 出力先
├── docker-compose.yml
├── Makefile
└── requirements.txt
```

## トラブルシューティング

### Reddit API認証エラー

```
ValueError: Reddit API credentials not found
```

→ `.env`ファイルに`REDDIT_CLIENT_ID`と`REDDIT_CLIENT_SECRET`を設定

### Ollama接続エラー

```
requests.exceptions.ConnectionError
```

→ `ollama serve`が起動しているか確認

### DB接続エラー

```
psycopg2.OperationalError: could not connect
```

→ `make db`でPostgreSQLを起動

## 今後の拡張

- [ ] Twitter/X対応
- [ ] ProductHunt対応
- [ ] Hacker News対応
- [ ] Webダッシュボード
- [ ] 自動定期実行（Cron）
