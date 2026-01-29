# CLAUDE.md

このプロジェクトでClaude Codeを使用する際のルール。

## トークン節約ルール
- **大量のファイル変更**や**コードベース全体の調査**が必要な場合、作業前にユーザーに確認し、Sonnet（`model: haiku` or `model: sonnet`）での実行を提案する
- 単純な検索・置換作業、大量のファイル作成などはSonnetに委譲を検討
- 調査タスクは`subagent_type: Explore`を積極的に使用
