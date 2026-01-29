#!/usr/bin/env python3
"""Streamlit dashboard for Complaint Collector."""
import os
import sys

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="Complaint Collector",
    page_icon="📊",
    layout="wide"
)


@st.cache_resource
def get_connection():
    """Get database connection."""
    return psycopg2.connect(
        host=os.getenv('DB_HOST', 'localhost'),
        port=os.getenv('DB_PORT', '5434'),
        database=os.getenv('DB_NAME', 'complaint_collector'),
        user=os.getenv('DB_USER', 'collector'),
        password=os.getenv('DB_PASSWORD', 'collector123')
    )


def get_stats():
    """Get summary statistics."""
    conn = get_connection()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT COUNT(*) as count FROM posts")
        total_posts = cur.fetchone()['count']

        cur.execute("SELECT COUNT(*) as count FROM classifications")
        total_classified = cur.fetchone()['count']

        cur.execute("SELECT COUNT(*) as count FROM classifications WHERE is_complaint = true")
        total_complaints = cur.fetchone()['count']

        cur.execute(
            "SELECT COUNT(*) as count FROM classifications "
            "WHERE is_complaint = true AND business_potential >= 4"
        )
        high_potential = cur.fetchone()['count']

    return {
        'total_posts': total_posts,
        'total_classified': total_classified,
        'total_complaints': total_complaints,
        'high_potential': high_potential
    }


def get_complaints_df():
    """Get complaints as DataFrame."""
    conn = get_connection()
    query = """
        SELECT
            p.id,
            s.name AS source,
            p.title,
            p.body,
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
            c.keywords
        FROM posts p
        JOIN sources s ON p.source_id = s.id
        LEFT JOIN classifications c ON p.id = c.post_id
        ORDER BY c.business_potential DESC NULLS LAST, p.score DESC
    """
    return pd.read_sql(query, conn)


def get_type_distribution():
    """Get complaint type distribution."""
    conn = get_connection()
    query = """
        SELECT complaint_type, COUNT(*) as count
        FROM classifications
        WHERE is_complaint = true
        GROUP BY complaint_type
        ORDER BY count DESC
    """
    return pd.read_sql(query, conn)


def get_source_distribution():
    """Get source distribution."""
    conn = get_connection()
    query = """
        SELECT s.name as source, COUNT(*) as count
        FROM posts p
        JOIN sources s ON p.source_id = s.id
        JOIN classifications c ON p.id = c.post_id
        WHERE c.is_complaint = true
        GROUP BY s.name
        ORDER BY count DESC
    """
    return pd.read_sql(query, conn)


def main():
    st.title("📊 Complaint Collector Dashboard")
    st.markdown("Reddit等から収集した不満・課題を分析するダッシュボード")

    # Stats
    stats = get_stats()

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("総投稿数", stats['total_posts'])
    with col2:
        st.metric("分類済み", stats['total_classified'])
    with col3:
        st.metric("不満件数", stats['total_complaints'])
    with col4:
        st.metric("高ポテンシャル", stats['high_potential'], help="business_potential >= 4")

    st.divider()

    # Charts
    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("📈 不満タイプ別分布")
        type_df = get_type_distribution()
        if not type_df.empty:
            fig = px.pie(
                type_df,
                values='count',
                names='complaint_type',
                hole=0.4
            )
            fig.update_layout(margin=dict(t=0, b=0, l=0, r=0))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("データがありません")

    with col_right:
        st.subheader("📍 ソース別分布")
        source_df = get_source_distribution()
        if not source_df.empty:
            fig = px.bar(
                source_df,
                x='source',
                y='count',
                color='count',
                color_continuous_scale='Blues'
            )
            fig.update_layout(margin=dict(t=0, b=0, l=0, r=0), showlegend=False)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("データがありません")

    st.divider()

    # Filters
    st.subheader("🔍 投稿一覧")

    df = get_complaints_df()

    col_f1, col_f2, col_f3 = st.columns(3)
    with col_f1:
        filter_complaint = st.selectbox(
            "不満のみ",
            options=["すべて", "不満のみ", "不満以外"],
            index=1
        )
    with col_f2:
        min_potential = st.slider("最小ビジネスポテンシャル", 1, 5, 1)
    with col_f3:
        sources = ["すべて"] + df['source'].unique().tolist()
        filter_source = st.selectbox("ソース", options=sources)

    # Apply filters
    filtered_df = df.copy()

    if filter_complaint == "不満のみ":
        filtered_df = filtered_df[filtered_df['is_complaint'] == True]
    elif filter_complaint == "不満以外":
        filtered_df = filtered_df[filtered_df['is_complaint'] == False]

    if min_potential > 1:
        filtered_df = filtered_df[filtered_df['business_potential'] >= min_potential]

    if filter_source != "すべて":
        filtered_df = filtered_df[filtered_df['source'] == filter_source]

    st.caption(f"表示件数: {len(filtered_df)} / {len(df)}")

    # Display posts
    for _, row in filtered_df.iterrows():
        with st.expander(f"**{row['title'][:80]}{'...' if len(row['title']) > 80 else ''}**"):
            col_info, col_score = st.columns([3, 1])

            with col_info:
                st.markdown(f"**ソース:** r/{row['source']}")
                st.markdown(f"**要約:** {row['summary'] or 'N/A'}")
                if row['body']:
                    st.markdown(f"**本文:** {row['body'][:300]}{'...' if len(row['body'] or '') > 300 else ''}")
                if row['keywords']:
                    st.markdown(f"**キーワード:** {', '.join(row['keywords'])}")
                st.markdown(f"[元投稿を見る]({row['url']})")

            with col_score:
                if row['is_complaint']:
                    st.markdown(f"""
                    | 指標 | 値 |
                    |------|-----|
                    | タイプ | `{row['complaint_type']}` |
                    | 痛みレベル | {'⭐' * (row['pain_level'] or 0)} |
                    | 解決可能性 | {'⭐' * (row['solvability'] or 0)} |
                    | ビジネスP | {'⭐' * (row['business_potential'] or 0)} |
                    | Score | {row['score']} |
                    | Comments | {row['num_comments']} |
                    """)
                else:
                    st.info("不満ではない投稿")


if __name__ == '__main__':
    main()
