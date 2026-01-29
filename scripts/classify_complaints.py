#!/usr/bin/env python3
"""Classify posts using local LLM (Ollama)."""
import os
import sys
import json
import argparse
import logging
from typing import Optional
import re

import requests
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Valid complaint types
VALID_COMPLAINT_TYPES = [
    'ux_problem', 'missing_feature', 'price_issue', 'reliability',
    'support', 'integration', 'performance', 'other'
]

CLASSIFICATION_PROMPT = """Analyze the following Reddit post and determine if it contains complaints, frustrations, or problems that could be business opportunities.

Title: {title}
Body: {body}

Respond ONLY with valid JSON (no markdown, no explanation):
{{
  "is_complaint": true or false,
  "complaint_type": "one of: ux_problem, missing_feature, price_issue, reliability, support, integration, performance, other",
  "pain_level": 1-5,
  "solvability": 1-5,
  "business_potential": 1-5,
  "summary": "30 character max summary in Japanese",
  "keywords": ["keyword1", "keyword2"]
}}

Guidelines:
- is_complaint: true if post expresses frustration, problem, complaint, or unmet need
- complaint_type: categorize the main issue
- pain_level: 5=critical business impact, 1=minor inconvenience
- solvability: 5=easily solvable with software, 1=structural/unsolvable issue
- business_potential: consider pain_level × solvability
- If not a complaint, set is_complaint=false and use reasonable defaults for other fields

JSON only:"""


class ComplaintClassifier:
    """Classify posts using Ollama LLM."""

    def __init__(self):
        self.conn = self._get_db_connection()
        self.ollama_host = os.getenv('OLLAMA_HOST', 'http://localhost:11434')
        self.model = os.getenv('OLLAMA_MODEL', 'llama3.1:8b')

    def _get_db_connection(self):
        """Create database connection."""
        return psycopg2.connect(
            host=os.getenv('DB_HOST', 'localhost'),
            port=os.getenv('DB_PORT', '5433'),
            database=os.getenv('DB_NAME', 'complaint_collector'),
            user=os.getenv('DB_USER', 'collector'),
            password=os.getenv('DB_PASSWORD', 'collector123')
        )

    def get_unclassified_posts(self, limit: Optional[int] = None) -> list:
        """Get posts that haven't been classified yet."""
        query = """
            SELECT p.id, p.title, p.body, s.name as source_name
            FROM posts p
            JOIN sources s ON p.source_id = s.id
            LEFT JOIN classifications c ON p.id = c.post_id
            WHERE c.id IS NULL
            ORDER BY p.created_utc DESC
        """
        if limit:
            query += f" LIMIT {limit}"

        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query)
            return cur.fetchall()

    def classify_post(self, title: str, body: Optional[str]) -> dict:
        """Send post to LLM for classification."""
        prompt = CLASSIFICATION_PROMPT.format(
            title=title,
            body=body or "(no body text)"
        )

        try:
            response = requests.post(
                f"{self.ollama_host}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": 0.1,
                        "num_predict": 500
                    }
                },
                timeout=60
            )
            response.raise_for_status()

            result = response.json()
            response_text = result.get('response', '')

            return self._parse_llm_response(response_text)

        except requests.exceptions.RequestException as e:
            logger.error(f"Ollama request failed: {e}")
            return self._default_classification()
        except Exception as e:
            logger.error(f"Classification error: {e}")
            return self._default_classification()

    def _parse_llm_response(self, response_text: str) -> dict:
        """Parse and validate LLM JSON response."""
        # Try to extract JSON from response
        try:
            # First try direct parse
            data = json.loads(response_text.strip())
        except json.JSONDecodeError:
            # Try to find JSON in response
            json_match = re.search(r'\{[^{}]*\}', response_text, re.DOTALL)
            if json_match:
                try:
                    data = json.loads(json_match.group())
                except json.JSONDecodeError:
                    logger.warning(f"Could not parse JSON from: {response_text[:200]}")
                    return self._default_classification()
            else:
                logger.warning(f"No JSON found in: {response_text[:200]}")
                return self._default_classification()

        # Validate and sanitize
        return {
            'is_complaint': bool(data.get('is_complaint', False)),
            'complaint_type': data.get('complaint_type', 'other')
                if data.get('complaint_type') in VALID_COMPLAINT_TYPES else 'other',
            'pain_level': max(1, min(5, int(data.get('pain_level', 1)))),
            'solvability': max(1, min(5, int(data.get('solvability', 1)))),
            'business_potential': max(1, min(5, int(data.get('business_potential', 1)))),
            'summary': str(data.get('summary', ''))[:100],
            'keywords': data.get('keywords', [])[:10] if isinstance(data.get('keywords'), list) else [],
            'raw_response': response_text
        }

    def _default_classification(self) -> dict:
        """Return default classification when LLM fails."""
        return {
            'is_complaint': False,
            'complaint_type': 'other',
            'pain_level': 1,
            'solvability': 1,
            'business_potential': 1,
            'summary': 'Classification failed',
            'keywords': [],
            'raw_response': None
        }

    def save_classification(self, post_id: int, classification: dict) -> int:
        """Save classification result to database."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO classifications (
                    post_id, is_complaint, complaint_type, pain_level,
                    solvability, business_potential, summary, keywords, raw_response
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    post_id,
                    classification['is_complaint'],
                    classification['complaint_type'],
                    classification['pain_level'],
                    classification['solvability'],
                    classification['business_potential'],
                    classification['summary'],
                    classification['keywords'],
                    json.dumps({'response': classification.get('raw_response')})
                        if classification.get('raw_response') else None
                )
            )
            self.conn.commit()
            return cur.fetchone()[0]

    def classify_all(self, limit: Optional[int] = None) -> int:
        """Classify all unclassified posts."""
        posts = self.get_unclassified_posts(limit)
        logger.info(f"Found {len(posts)} unclassified posts")

        classified_count = 0
        for i, post in enumerate(posts, 1):
            logger.info(f"[{i}/{len(posts)}] Classifying: {post['title'][:50]}...")

            classification = self.classify_post(post['title'], post['body'])
            self.save_classification(post['id'], classification)

            status = "COMPLAINT" if classification['is_complaint'] else "not complaint"
            logger.info(f"  -> {status} (potential: {classification['business_potential']})")

            classified_count += 1

        return classified_count

    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def main():
    parser = argparse.ArgumentParser(description='Classify posts using LLM')
    parser.add_argument(
        '-l', '--limit',
        type=int,
        help='Maximum posts to classify'
    )
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    try:
        with ComplaintClassifier() as classifier:
            count = classifier.classify_all(limit=args.limit)
            logger.info(f"Classification complete! Classified {count} posts.")
    except Exception as e:
        logger.error(f"Classification failed: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
