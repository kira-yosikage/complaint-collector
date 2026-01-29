-- データソース（将来の拡張用）
CREATE TABLE platforms (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    is_active BOOLEAN DEFAULT true
);

INSERT INTO platforms (code, name) VALUES
('reddit', 'Reddit'),
('twitter', 'Twitter/X'),
('producthunt', 'ProductHunt'),
('hackernews', 'Hacker News');

-- 収集対象（サブレディット等）
CREATE TABLE sources (
    id SERIAL PRIMARY KEY,
    platform_id INTEGER REFERENCES platforms(id),
    name VARCHAR(100) NOT NULL,
    description TEXT,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(platform_id, name)
);

-- 収集した投稿
CREATE TABLE posts (
    id SERIAL PRIMARY KEY,
    platform_id INTEGER REFERENCES platforms(id),
    external_id VARCHAR(50) NOT NULL,
    source_id INTEGER REFERENCES sources(id),
    title TEXT NOT NULL,
    body TEXT,
    author VARCHAR(100),
    score INTEGER,
    num_comments INTEGER,
    url TEXT,
    created_utc TIMESTAMPTZ,
    fetched_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(platform_id, external_id)
);

-- LLM分類結果
CREATE TABLE classifications (
    id SERIAL PRIMARY KEY,
    post_id INTEGER REFERENCES posts(id) ON DELETE CASCADE,
    is_complaint BOOLEAN,
    complaint_type VARCHAR(50),
    pain_level INTEGER CHECK (pain_level >= 1 AND pain_level <= 5),
    solvability INTEGER CHECK (solvability >= 1 AND solvability <= 5),
    business_potential INTEGER CHECK (business_potential >= 1 AND business_potential <= 5),
    summary TEXT,
    keywords TEXT[],
    raw_response JSONB,
    classified_at TIMESTAMPTZ DEFAULT NOW()
);

-- 不満の種類マスタ
CREATE TABLE complaint_types (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    description TEXT
);

INSERT INTO complaint_types (code, name, description) VALUES
('ux_problem', 'UX/UI問題', '使いにくい、わかりにくい'),
('missing_feature', '機能不足', '欲しい機能がない'),
('price_issue', '価格問題', '高すぎる、コスパが悪い'),
('reliability', '信頼性', 'バグ、ダウンタイム、データ損失'),
('support', 'サポート', 'サポートが悪い、対応が遅い'),
('integration', '連携', '他ツールと連携できない'),
('performance', 'パフォーマンス', '遅い、重い'),
('other', 'その他', 'その他の不満');

-- 初期サブレディット設定
INSERT INTO sources (platform_id, name, description) VALUES
((SELECT id FROM platforms WHERE code = 'reddit'), 'startups', '起業家の課題・不満'),
((SELECT id FROM platforms WHERE code = 'reddit'), 'SaaS', 'SaaS利用者の不満'),
((SELECT id FROM platforms WHERE code = 'reddit'), 'Entrepreneur', 'ビジネス課題'),
((SELECT id FROM platforms WHERE code = 'reddit'), 'smallbusiness', '中小企業の課題'),
((SELECT id FROM platforms WHERE code = 'reddit'), 'webdev', '開発者の不満'),
((SELECT id FROM platforms WHERE code = 'reddit'), 'productivity', '生産性ツールの不満');

-- インデックス
CREATE INDEX idx_posts_platform_source ON posts(platform_id, source_id);
CREATE INDEX idx_posts_created_utc ON posts(created_utc);
CREATE INDEX idx_classifications_post_id ON classifications(post_id);
CREATE INDEX idx_classifications_complaint_type ON classifications(complaint_type);
CREATE INDEX idx_classifications_business_potential ON classifications(business_potential);

-- ビュー: 高ポテンシャル投稿
CREATE VIEW v_high_potential_posts AS
SELECT
    p.id,
    s.name AS source_name,
    p.title,
    c.summary,
    c.complaint_type,
    c.pain_level,
    c.solvability,
    c.business_potential,
    c.keywords,
    p.score,
    p.num_comments,
    p.url,
    p.created_utc
FROM posts p
JOIN sources s ON p.source_id = s.id
JOIN classifications c ON p.id = c.post_id
WHERE c.is_complaint = true
  AND c.business_potential >= 3
ORDER BY c.business_potential DESC, c.pain_level DESC;
