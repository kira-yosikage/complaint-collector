#!/usr/bin/env python3
"""Export classified complaints to CSV/JSON for NotebookLM."""
import os
import sys
import csv
import json
import argparse
import logging
from datetime import datetime
from typing import Optional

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


class DataExporter:
    """Export classified data to various formats."""

    def __init__(self):
        self.conn = self._get_db_connection()
        self.export_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data', 'exports'
        )
        os.makedirs(self.export_dir, exist_ok=True)

    def _get_db_connection(self):
        """Create database connection."""
        return psycopg2.connect(
            host=os.getenv('DB_HOST', 'localhost'),
            port=os.getenv('DB_PORT', '5433'),
            database=os.getenv('DB_NAME', 'complaint_collector'),
            user=os.getenv('DB_USER', 'collector'),
            password=os.getenv('DB_PASSWORD', 'collector123')
        )

    def get_classified_posts(
        self,
        complaints_only: bool = True,
        min_potential: int = 1
    ) -> list:
        """Get classified posts from database."""
        query = """
            SELECT
                p.id,
                s.name AS source_name,
                p.title,
                p.body,
                p.author,
                p.score,
                p.num_comments,
                p.url,
                p.created_utc,
                c.is_complaint,
                c.complaint_type,
                c.pain_level,
                c.solvability,
                c.business_potential,
                c.summary,
                c.keywords,
                c.classified_at
            FROM posts p
            JOIN sources s ON p.source_id = s.id
            JOIN classifications c ON p.id = c.post_id
            WHERE 1=1
        """
        params = []

        if complaints_only:
            query += " AND c.is_complaint = true"

        if min_potential > 1:
            query += " AND c.business_potential >= %s"
            params.append(min_potential)

        query += " ORDER BY c.business_potential DESC, c.pain_level DESC"

        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params)
            return cur.fetchall()

    def export_csv(
        self,
        filename: Optional[str] = None,
        complaints_only: bool = True,
        min_potential: int = 1
    ) -> str:
        """Export to CSV format (for NotebookLM)."""
        if not filename:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"complaints_{timestamp}.csv"

        filepath = os.path.join(self.export_dir, filename)
        posts = self.get_classified_posts(complaints_only, min_potential)

        fieldnames = [
            'id', 'source_name', 'title', 'summary', 'complaint_type',
            'pain_level', 'solvability', 'business_potential', 'keywords',
            'score', 'num_comments', 'url', 'created_utc'
        ]

        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

            for post in posts:
                row = {
                    'id': post['id'],
                    'source_name': post['source_name'],
                    'title': post['title'],
                    'summary': post['summary'],
                    'complaint_type': post['complaint_type'],
                    'pain_level': post['pain_level'],
                    'solvability': post['solvability'],
                    'business_potential': post['business_potential'],
                    'keywords': ','.join(post['keywords']) if post['keywords'] else '',
                    'score': post['score'],
                    'num_comments': post['num_comments'],
                    'url': post['url'],
                    'created_utc': post['created_utc'].isoformat() if post['created_utc'] else ''
                }
                writer.writerow(row)

        logger.info(f"Exported {len(posts)} posts to {filepath}")
        return filepath

    def export_json(
        self,
        filename: Optional[str] = None,
        complaints_only: bool = True,
        min_potential: int = 1
    ) -> str:
        """Export to JSON format (for detailed analysis)."""
        if not filename:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"complaints_{timestamp}.json"

        filepath = os.path.join(self.export_dir, filename)
        posts = self.get_classified_posts(complaints_only, min_potential)

        # Group by business potential
        high_potential = [p for p in posts if p['business_potential'] >= 4]
        medium_potential = [p for p in posts if 2 <= p['business_potential'] < 4]
        low_potential = [p for p in posts if p['business_potential'] < 2]

        # Convert datetime objects to ISO format
        def serialize_post(post):
            return {
                **{k: v for k, v in post.items() if k not in ['created_utc', 'classified_at']},
                'created_utc': post['created_utc'].isoformat() if post['created_utc'] else None,
                'classified_at': post['classified_at'].isoformat() if post['classified_at'] else None
            }

        export_data = {
            'exported_at': datetime.now().isoformat(),
            'total_posts': len(posts),
            'summary': {
                'high_potential_count': len(high_potential),
                'medium_potential_count': len(medium_potential),
                'low_potential_count': len(low_potential),
                'by_type': self._count_by_type(posts),
                'by_source': self._count_by_source(posts)
            },
            'high_potential': [serialize_post(p) for p in high_potential],
            'medium_potential': [serialize_post(p) for p in medium_potential],
            'low_potential': [serialize_post(p) for p in low_potential]
        }

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2)

        logger.info(f"Exported {len(posts)} posts to {filepath}")
        return filepath

    def _count_by_type(self, posts: list) -> dict:
        """Count posts by complaint type."""
        counts = {}
        for post in posts:
            ct = post['complaint_type']
            counts[ct] = counts.get(ct, 0) + 1
        return dict(sorted(counts.items(), key=lambda x: x[1], reverse=True))

    def _count_by_source(self, posts: list) -> dict:
        """Count posts by source."""
        counts = {}
        for post in posts:
            src = post['source_name']
            counts[src] = counts.get(src, 0) + 1
        return dict(sorted(counts.items(), key=lambda x: x[1], reverse=True))

    def print_summary(self):
        """Print summary statistics."""
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Total posts
            cur.execute("SELECT COUNT(*) as count FROM posts")
            total_posts = cur.fetchone()['count']

            # Classified posts
            cur.execute("SELECT COUNT(*) as count FROM classifications")
            total_classified = cur.fetchone()['count']

            # Complaints
            cur.execute("SELECT COUNT(*) as count FROM classifications WHERE is_complaint = true")
            total_complaints = cur.fetchone()['count']

            # High potential
            cur.execute(
                "SELECT COUNT(*) as count FROM classifications "
                "WHERE is_complaint = true AND business_potential >= 4"
            )
            high_potential = cur.fetchone()['count']

            # By type
            cur.execute("""
                SELECT complaint_type, COUNT(*) as count
                FROM classifications
                WHERE is_complaint = true
                GROUP BY complaint_type
                ORDER BY count DESC
            """)
            by_type = cur.fetchall()

        print("\n=== Complaint Collection Summary ===")
        print(f"Total posts:        {total_posts}")
        print(f"Classified:         {total_classified}")
        print(f"Complaints found:   {total_complaints}")
        print(f"High potential:     {high_potential}")
        print("\nBy Type:")
        for row in by_type:
            print(f"  {row['complaint_type']:20} {row['count']}")
        print()

    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def main():
    parser = argparse.ArgumentParser(description='Export classified complaints')
    parser.add_argument(
        '-f', '--format',
        choices=['csv', 'json', 'both'],
        default='csv',
        help='Export format (default: csv)'
    )
    parser.add_argument(
        '-o', '--output',
        help='Output filename'
    )
    parser.add_argument(
        '--all',
        action='store_true',
        help='Include non-complaints'
    )
    parser.add_argument(
        '-m', '--min-potential',
        type=int,
        default=1,
        help='Minimum business potential (1-5, default: 1)'
    )
    parser.add_argument(
        '-s', '--summary',
        action='store_true',
        help='Print summary only'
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
        with DataExporter() as exporter:
            if args.summary:
                exporter.print_summary()
                return

            complaints_only = not args.all

            if args.format in ['csv', 'both']:
                filepath = exporter.export_csv(
                    filename=args.output,
                    complaints_only=complaints_only,
                    min_potential=args.min_potential
                )
                print(f"CSV exported: {filepath}")

            if args.format in ['json', 'both']:
                filepath = exporter.export_json(
                    filename=args.output if args.format == 'json' else None,
                    complaints_only=complaints_only,
                    min_potential=args.min_potential
                )
                print(f"JSON exported: {filepath}")

            exporter.print_summary()

    except Exception as e:
        logger.error(f"Export failed: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
