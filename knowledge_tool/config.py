"""
設定管理モジュール
プロジェクトパス、出力パスなどの設定を管理します
"""
import os
from pathlib import Path

# プロジェクトのルートディレクトリを取得
# このファイルが knowledge_tool/config.py にあることを前提とする
BASE_DIR = Path(__file__).parent.parent

# プロジェクトフォルダのパス
PROJECT_A_DIR = BASE_DIR / "Aプロジェクト"
PROJECT_B_DIR = BASE_DIR / "Bプロジェクト"

# 出力ファイルのパス
OUTPUT_MD_FILE = BASE_DIR / "統合ナレッジベース.md"

# ChromaDBの保存先
CHROMA_DB_DIR = BASE_DIR / "chroma_db"

# ベクトル検索の設定
# 検索結果の最大件数
MAX_SEARCH_RESULTS = 5

# 埋め込みモデルの設定
# 日本語対応のモデルを使用
EMBEDDING_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# チャンクサイズ（文字数）
CHUNK_SIZE = 500
CHUNK_OVERLAP = 50

