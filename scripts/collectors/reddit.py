#!/usr/bin/env python3
"""Reddit collector using PRAW."""
import os
import sys
import argparse
from datetime import datetime, timezone
from typing import Optional
import logging

import praw
from praw.models import Submission
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from collectors.base import BaseCollector

load_dotenv()

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class RedditCollector(BaseCollector):
    """Collector for Reddit posts using PRAW."""

    def __init__(self):
        super().__init__(platform_code='reddit')
        self.reddit = self._create_reddit_client()

    def _create_reddit_client(self) -> praw.Reddit:
        """Create authenticated Reddit client."""
        client_id = os.getenv('REDDIT_CLIENT_ID')
        client_secret = os.getenv('REDDIT_CLIENT_SECRET')
        user_agent = os.getenv('REDDIT_USER_AGENT', 'complaint-collector/1.0')

        if not client_id or not client_secret:
            raise ValueError(
                "Reddit API credentials not found. "
                "Set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET environment variables."
            )

        return praw.Reddit(
            client_id=client_id,
            client_secret=client_secret,
            user_agent=user_agent
        )

    def collect(self, source_name: Optional[str] = None, limit: int = 100) -> int:
        """
        Collect posts from subreddit(s).

        Args:
            source_name: Specific subreddit name (without r/)
            limit: Maximum posts to collect per subreddit

        Returns:
            Total number of new posts saved
        """
        total_saved = 0

        if source_name:
            # Collect from specific subreddit
            sources = [{'name': source_name}]
        else:
            # Collect from all active sources
            sources = self.get_active_sources()

        for source in sources:
            subreddit_name = source['name']
            logger.info(f"Collecting from r/{subreddit_name}...")

            try:
                saved = self._collect_from_subreddit(subreddit_name, limit)
                total_saved += saved
                logger.info(f"  Saved {saved} new posts from r/{subreddit_name}")
            except Exception as e:
                logger.error(f"  Error collecting from r/{subreddit_name}: {e}")

        return total_saved

    def _collect_from_subreddit(self, subreddit_name: str, limit: int) -> int:
        """Collect posts from a single subreddit."""
        source_id = self.get_source_id(subreddit_name)
        subreddit = self.reddit.subreddit(subreddit_name)
        saved_count = 0

        # Collect from multiple listings for variety
        submissions = []

        # Hot posts
        try:
            submissions.extend(list(subreddit.hot(limit=limit // 3)))
        except Exception as e:
            logger.warning(f"  Could not fetch hot posts: {e}")

        # New posts
        try:
            submissions.extend(list(subreddit.new(limit=limit // 3)))
        except Exception as e:
            logger.warning(f"  Could not fetch new posts: {e}")

        # Top posts (past week)
        try:
            submissions.extend(list(subreddit.top(time_filter='week', limit=limit // 3)))
        except Exception as e:
            logger.warning(f"  Could not fetch top posts: {e}")

        # Deduplicate by ID
        seen_ids = set()
        unique_submissions = []
        for sub in submissions:
            if sub.id not in seen_ids:
                seen_ids.add(sub.id)
                unique_submissions.append(sub)

        for submission in unique_submissions:
            try:
                post_id = self._save_submission(submission, source_id)
                if post_id:
                    saved_count += 1
            except Exception as e:
                logger.warning(f"  Error saving post {submission.id}: {e}")

        return saved_count

    def _save_submission(self, submission: Submission, source_id: int) -> Optional[int]:
        """Save a Reddit submission to the database."""
        # Convert UTC timestamp to datetime
        created_utc = datetime.fromtimestamp(
            submission.created_utc,
            tz=timezone.utc
        )

        # Get selftext (body), handling different post types
        body = submission.selftext if hasattr(submission, 'selftext') else None
        if body == '[removed]' or body == '[deleted]':
            body = None

        return self.save_post(
            external_id=submission.id,
            source_id=source_id,
            title=submission.title,
            body=body,
            author=str(submission.author) if submission.author else '[deleted]',
            score=submission.score,
            num_comments=submission.num_comments,
            url=f"https://reddit.com{submission.permalink}",
            created_utc=created_utc
        )


def main():
    parser = argparse.ArgumentParser(description='Collect posts from Reddit')
    parser.add_argument(
        '-s', '--subreddit',
        help='Specific subreddit to collect from (e.g., "startups")'
    )
    parser.add_argument(
        '-l', '--limit',
        type=int,
        default=100,
        help='Maximum posts to collect per subreddit (default: 100)'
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
        with RedditCollector() as collector:
            total = collector.collect(
                source_name=args.subreddit,
                limit=args.limit
            )
            logger.info(f"Collection complete! Saved {total} new posts.")
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Collection failed: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
