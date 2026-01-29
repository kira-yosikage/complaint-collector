#!/usr/bin/env python3
"""Seed dummy data for testing."""
import os
import sys
from datetime import datetime, timezone, timedelta
import random

import psycopg2
from dotenv import load_dotenv

load_dotenv()

DUMMY_POSTS = [
    {
        "title": "Why is Notion so slow on large databases?",
        "body": "I have a database with about 5000 entries and it takes forever to load. Anyone else experiencing this? It's becoming unusable for our team.",
        "source": "productivity",
        "score": 234,
        "num_comments": 89,
        "is_complaint": True,
        "complaint_type": "performance",
        "pain_level": 4,
        "solvability": 4,
        "business_potential": 4,
        "summary": "Notionの大規模DB表示が遅い",
        "keywords": ["Notion", "performance", "database", "slow"]
    },
    {
        "title": "Stripe fees are killing my margins",
        "body": "Running a SaaS with $29/mo pricing. Between Stripe's 2.9% + $0.30 and chargebacks, I'm losing almost 5% on every transaction. Any alternatives?",
        "source": "SaaS",
        "score": 156,
        "num_comments": 67,
        "is_complaint": True,
        "complaint_type": "price_issue",
        "pain_level": 4,
        "solvability": 3,
        "business_potential": 3,
        "summary": "Stripe手数料が利益を圧迫",
        "keywords": ["Stripe", "fees", "payment", "SaaS"]
    },
    {
        "title": "Can't integrate Zapier with our custom API",
        "body": "We built a custom REST API but Zapier's webhook triggers are so limited. Need to poll every 15 minutes instead of real-time. This is a dealbreaker.",
        "source": "webdev",
        "score": 89,
        "num_comments": 34,
        "is_complaint": True,
        "complaint_type": "integration",
        "pain_level": 3,
        "solvability": 5,
        "business_potential": 4,
        "summary": "Zapierのwebhook制限が厳しい",
        "keywords": ["Zapier", "API", "webhook", "integration"]
    },
    {
        "title": "Launched my MVP - feedback welcome!",
        "body": "Just shipped my first SaaS product after 3 months of development. Would love to get your thoughts on the landing page and pricing.",
        "source": "startups",
        "score": 45,
        "num_comments": 23,
        "is_complaint": False,
        "complaint_type": "other",
        "pain_level": 1,
        "solvability": 1,
        "business_potential": 1,
        "summary": "MVP発表、フィードバック募集",
        "keywords": ["MVP", "launch", "SaaS"]
    },
    {
        "title": "AWS billing is impossible to understand",
        "body": "Got a $2000 bill this month when I expected $500. Spent 3 hours trying to figure out what caused it. The cost explorer is useless. How do you all manage this?",
        "source": "webdev",
        "score": 312,
        "num_comments": 145,
        "is_complaint": True,
        "complaint_type": "ux_problem",
        "pain_level": 5,
        "solvability": 4,
        "business_potential": 5,
        "summary": "AWS請求が複雑で理解困難",
        "keywords": ["AWS", "billing", "cost", "cloud"]
    },
    {
        "title": "Intercom support never responds",
        "body": "Been waiting 5 days for a response on a critical bug affecting our customers. This is unacceptable for what we're paying. Looking for alternatives.",
        "source": "SaaS",
        "score": 78,
        "num_comments": 41,
        "is_complaint": True,
        "complaint_type": "support",
        "pain_level": 4,
        "solvability": 3,
        "business_potential": 3,
        "summary": "Intercomサポート応答なし",
        "keywords": ["Intercom", "support", "customer service"]
    },
    {
        "title": "Hiring developers is so expensive now",
        "body": "Trying to hire a senior React developer. Salaries have gone up 50% in 2 years. Small businesses can't compete with FAANG.",
        "source": "smallbusiness",
        "score": 201,
        "num_comments": 112,
        "is_complaint": True,
        "complaint_type": "price_issue",
        "pain_level": 4,
        "solvability": 2,
        "business_potential": 2,
        "summary": "開発者採用コストが高騰",
        "keywords": ["hiring", "developers", "salary", "React"]
    },
    {
        "title": "Shopify keeps crashing during flash sales",
        "body": "Every time we run a flash sale, our Shopify store goes down for 10-15 minutes. Lost $50k in sales last Black Friday. Support says it's 'expected behavior'.",
        "source": "Entrepreneur",
        "score": 445,
        "num_comments": 203,
        "is_complaint": True,
        "complaint_type": "reliability",
        "pain_level": 5,
        "solvability": 3,
        "business_potential": 4,
        "summary": "Shopifyがセール時にダウン",
        "keywords": ["Shopify", "crash", "e-commerce", "reliability"]
    },
    {
        "title": "Best books for first-time founders?",
        "body": "Starting my entrepreneurship journey. What are the must-read books you'd recommend?",
        "source": "startups",
        "score": 123,
        "num_comments": 87,
        "is_complaint": False,
        "complaint_type": "other",
        "pain_level": 1,
        "solvability": 1,
        "business_potential": 1,
        "summary": "起業家向け書籍推薦依頼",
        "keywords": ["books", "founders", "startup"]
    },
    {
        "title": "Slack is eating our productivity",
        "body": "Constant notifications, 50+ channels, impossible to find anything. We're spending more time on Slack than actual work. Anyone found a solution?",
        "source": "productivity",
        "score": 567,
        "num_comments": 234,
        "is_complaint": True,
        "complaint_type": "ux_problem",
        "pain_level": 4,
        "solvability": 4,
        "business_potential": 5,
        "summary": "Slack通知過多で生産性低下",
        "keywords": ["Slack", "notifications", "productivity", "communication"]
    },
]


def main():
    conn = psycopg2.connect(
        host=os.getenv('DB_HOST', 'localhost'),
        port=os.getenv('DB_PORT', '5434'),
        database=os.getenv('DB_NAME', 'complaint_collector'),
        user=os.getenv('DB_USER', 'collector'),
        password=os.getenv('DB_PASSWORD', 'collector123')
    )

    cur = conn.cursor()

    # Get platform_id for reddit
    cur.execute("SELECT id FROM platforms WHERE code = 'reddit'")
    platform_id = cur.fetchone()[0]

    print(f"Inserting {len(DUMMY_POSTS)} dummy posts...")

    for i, post in enumerate(DUMMY_POSTS):
        # Get or create source
        cur.execute(
            "SELECT id FROM sources WHERE platform_id = %s AND name = %s",
            (platform_id, post['source'])
        )
        result = cur.fetchone()
        if result:
            source_id = result[0]
        else:
            cur.execute(
                "INSERT INTO sources (platform_id, name, is_active) VALUES (%s, %s, true) RETURNING id",
                (platform_id, post['source'])
            )
            source_id = cur.fetchone()[0]

        # Insert post
        created_utc = datetime.now(timezone.utc) - timedelta(days=random.randint(1, 30))
        external_id = f"dummy_{i}_{random.randint(10000, 99999)}"

        cur.execute(
            """
            INSERT INTO posts (platform_id, external_id, source_id, title, body, author, score, num_comments, url, created_utc)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (platform_id, external_id, source_id, post['title'], post['body'],
             'test_user', post['score'], post['num_comments'],
             f"https://reddit.com/r/{post['source']}/comments/{external_id}", created_utc)
        )
        post_id = cur.fetchone()[0]

        # Insert classification
        cur.execute(
            """
            INSERT INTO classifications (post_id, is_complaint, complaint_type, pain_level, solvability, business_potential, summary, keywords)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (post_id, post['is_complaint'], post['complaint_type'],
             post['pain_level'], post['solvability'], post['business_potential'],
             post['summary'], post['keywords'])
        )

    conn.commit()
    cur.close()
    conn.close()

    print("Done! Dummy data inserted.")


if __name__ == '__main__':
    main()
