"""Base collector class for all platforms."""
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional
import psycopg2
from psycopg2.extras import RealDictCursor
import os
from dotenv import load_dotenv

load_dotenv()


class BaseCollector(ABC):
    """Abstract base class for platform collectors."""

    def __init__(self, platform_code: str):
        self.platform_code = platform_code
        self.conn = self._get_db_connection()
        self.platform_id = self._get_platform_id()

    def _get_db_connection(self):
        """Create database connection."""
        return psycopg2.connect(
            host=os.getenv('DB_HOST', 'localhost'),
            port=os.getenv('DB_PORT', '5433'),
            database=os.getenv('DB_NAME', 'complaint_collector'),
            user=os.getenv('DB_USER', 'collector'),
            password=os.getenv('DB_PASSWORD', 'collector123')
        )

    def _get_platform_id(self) -> int:
        """Get platform ID from database."""
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM platforms WHERE code = %s",
                (self.platform_code,)
            )
            result = cur.fetchone()
            if not result:
                raise ValueError(f"Platform '{self.platform_code}' not found in database")
            return result[0]

    def get_active_sources(self) -> list:
        """Get active sources for this platform."""
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, name, description
                FROM sources
                WHERE platform_id = %s AND is_active = true
                """,
                (self.platform_id,)
            )
            return cur.fetchall()

    def get_source_id(self, name: str) -> Optional[int]:
        """Get source ID by name, create if not exists."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT id FROM sources
                WHERE platform_id = %s AND name = %s
                """,
                (self.platform_id, name)
            )
            result = cur.fetchone()
            if result:
                return result[0]

            # Create new source
            cur.execute(
                """
                INSERT INTO sources (platform_id, name, is_active)
                VALUES (%s, %s, true)
                RETURNING id
                """,
                (self.platform_id, name)
            )
            self.conn.commit()
            return cur.fetchone()[0]

    def post_exists(self, external_id: str) -> bool:
        """Check if post already exists."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1 FROM posts
                WHERE platform_id = %s AND external_id = %s
                """,
                (self.platform_id, external_id)
            )
            return cur.fetchone() is not None

    def save_post(
        self,
        external_id: str,
        source_id: int,
        title: str,
        body: Optional[str],
        author: Optional[str],
        score: Optional[int],
        num_comments: Optional[int],
        url: Optional[str],
        created_utc: Optional[datetime]
    ) -> Optional[int]:
        """Save post to database. Returns post ID or None if already exists."""
        if self.post_exists(external_id):
            return None

        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO posts (
                    platform_id, external_id, source_id, title, body,
                    author, score, num_comments, url, created_utc
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    self.platform_id, external_id, source_id, title, body,
                    author, score, num_comments, url, created_utc
                )
            )
            self.conn.commit()
            return cur.fetchone()[0]

    @abstractmethod
    def collect(self, source_name: Optional[str] = None, limit: int = 100) -> int:
        """
        Collect posts from the platform.

        Args:
            source_name: Specific source to collect from (e.g., subreddit name)
            limit: Maximum posts to collect per source

        Returns:
            Number of new posts saved
        """
        pass

    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
