.PHONY: setup db db-stop migrate db-shell collect collect-sub classify export-csv export-json run clean dashboard

# 変数
PYTHON := python3
DB_CONTAINER := complaint_collector_db
DB_NAME := complaint_collector
DB_USER := collector
DB_PASS := collector123
DB_PORT := 5434

# ============================================
# セットアップ
# ============================================

setup:
	@echo "Setting up complaint-collector..."
	$(PYTHON) -m venv venv
	./venv/bin/pip install --upgrade pip
	./venv/bin/pip install -r requirements.txt
	@echo "Setup complete! Run 'source venv/bin/activate' to activate."

# ============================================
# データベース
# ============================================

db:
	docker-compose up -d db
	@echo "Waiting for PostgreSQL to be ready..."
	@sleep 3
	@docker exec $(DB_CONTAINER) pg_isready -U $(DB_USER) -d $(DB_NAME) || (echo "DB not ready, waiting..." && sleep 5)
	@echo "PostgreSQL is ready on port $(DB_PORT)"

db-stop:
	docker-compose down

migrate:
	@echo "Running migrations..."
	PGPASSWORD=$(DB_PASS) psql -h localhost -p $(DB_PORT) -U $(DB_USER) -d $(DB_NAME) -f backend/migrations/001_initial.sql
	@echo "Migration complete!"

db-shell:
	PGPASSWORD=$(DB_PASS) psql -h localhost -p $(DB_PORT) -U $(DB_USER) -d $(DB_NAME)

db-reset:
	docker-compose down -v
	$(MAKE) db
	@sleep 3
	$(MAKE) migrate

# ============================================
# 収集
# ============================================

collect:
	$(PYTHON) scripts/collectors/reddit.py

collect-sub:
	$(PYTHON) scripts/collectors/reddit.py --subreddit $(SUB)

# ============================================
# 分類
# ============================================

classify:
	$(PYTHON) scripts/classify_complaints.py

classify-limit:
	$(PYTHON) scripts/classify_complaints.py --limit $(LIMIT)

# ============================================
# エクスポート
# ============================================

export-csv:
	$(PYTHON) scripts/export_data.py --format csv

export-json:
	$(PYTHON) scripts/export_data.py --format json

export-all:
	$(PYTHON) scripts/export_data.py --format csv
	$(PYTHON) scripts/export_data.py --format json

# ============================================
# 一括実行
# ============================================

run: collect classify export-csv
	@echo "Pipeline complete!"

# ============================================
# ユーティリティ
# ============================================

clean:
	rm -rf venv
	rm -rf __pycache__ scripts/__pycache__ scripts/collectors/__pycache__
	find . -name "*.pyc" -delete
	@echo "Cleaned!"

dashboard:
	$(PYTHON) -m streamlit run scripts/dashboard.py

logs:
	tail -f logs/collect_$(shell date +%Y%m%d).log

stats:
	@echo "=== Collection Stats ==="
	@PGPASSWORD=$(DB_PASS) psql -h localhost -p $(DB_PORT) -U $(DB_USER) -d $(DB_NAME) -c \
		"SELECT s.name, COUNT(p.id) as posts, COUNT(c.id) as classified \
		 FROM sources s \
		 LEFT JOIN posts p ON s.id = p.source_id \
		 LEFT JOIN classifications c ON p.id = c.post_id \
		 GROUP BY s.name ORDER BY posts DESC;"
