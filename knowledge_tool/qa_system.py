"""
Q&Aシステムモジュール
統合ナレッジベースをベクトル化し、質問に対して類似度の高い情報を検索します
"""
import re
import os
from pathlib import Path
from typing import List, Dict
import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from knowledge_tool.config import (
    OUTPUT_MD_FILE,
    CHROMA_DB_DIR,
    EMBEDDING_MODEL_NAME,
    MAX_SEARCH_RESULTS,
    CHUNK_SIZE,
    CHUNK_OVERLAP
)

# ChromaDBのテレメトリーを無効化
os.environ["ANONYMIZED_TELEMETRY"] = "False"


class QASystem:
    """Q&Aシステムクラス"""
    
    def __init__(self):
        """初期化処理"""
        # 埋め込みモデルを読み込み
        print(f"埋め込みモデルを読み込み中: {EMBEDDING_MODEL_NAME}")
        self.embedder = SentenceTransformer(EMBEDDING_MODEL_NAME)
        
        # ChromaDBクライアントを初期化
        CHROMA_DB_DIR.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(
            path=str(CHROMA_DB_DIR),
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=True
            )
        )
        
        # コレクション名
        self.collection_name = "knowledge_base"
        
        # コレクションを取得または作成
        try:
            self.collection = self.client.get_collection(name=self.collection_name)
        except Exception:
            # コレクションが存在しない場合は新規作成
            self.collection = self.client.create_collection(name=self.collection_name)
    
    def split_into_chunks(self, text: str) -> List[str]:
        """
        テキストを意味のある単位（チャンク）に分割します
        
        Args:
            text: 分割するテキスト
            
        Returns:
            チャンクのリスト
        """
        chunks = []
        
        # まず見出し（#で始まる行）で分割
        sections = re.split(r'\n(?=#+\s)', text)
        
        for section in sections:
            # セクションが空の場合はスキップ
            if not section.strip():
                continue
            
            # セクションがチャンクサイズ以下の場合はそのまま追加
            if len(section) <= CHUNK_SIZE:
                chunks.append(section.strip())
            else:
                # セクションが大きい場合は段落で分割
                paragraphs = re.split(r'\n\n+', section)
                current_chunk = ""
                
                for para in paragraphs:
                    # 現在のチャンクに段落を追加してもサイズ内なら追加
                    if len(current_chunk) + len(para) + 2 <= CHUNK_SIZE:
                        current_chunk += "\n\n" + para if current_chunk else para
                    else:
                        # チャンクが満杯になったら保存して新しいチャンクを開始
                        if current_chunk:
                            chunks.append(current_chunk.strip())
                        current_chunk = para
                
                # 最後のチャンクを追加
                if current_chunk:
                    chunks.append(current_chunk.strip())
        
        return chunks
    
    def update_knowledge_base(self, md_file_path: Path = None):
        """
        ナレッジベースを更新します（統合MDファイルから読み込んでベクトル化）
        
        Args:
            md_file_path: MDファイルのパス（Noneの場合は設定ファイルから取得）
        """
        if md_file_path is None:
            md_file_path = OUTPUT_MD_FILE
        
        if not md_file_path.exists():
            raise FileNotFoundError(f"統合ナレッジベースファイルが見つかりません: {md_file_path}")
        
        # MDファイルを読み込み
        with open(md_file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # チャンクに分割
        chunks = self.split_into_chunks(content)
        print(f"{len(chunks)}個のチャンクに分割しました")
        
        # 既存のデータを削除
        try:
            self.client.delete_collection(name=self.collection_name)
        except Exception:
            pass  # コレクションが存在しない場合は無視
        
        # 新しいコレクションを作成
        try:
            self.collection = self.client.get_collection(name=self.collection_name)
        except Exception:
            self.collection = self.client.create_collection(name=self.collection_name)
        
        # 各チャンクをベクトル化して保存
        embeddings = self.embedder.encode(chunks, show_progress_bar=True)
        
        # ChromaDBに保存
        ids = [f"chunk_{i}" for i in range(len(chunks))]
        metadatas = [{"chunk_index": i, "text": chunk[:100]} for i, chunk in enumerate(chunks)]
        
        self.collection.add(
            ids=ids,
            embeddings=embeddings.tolist(),
            documents=chunks,
            metadatas=metadatas
        )
        
        print(f"ナレッジベースを更新しました: {len(chunks)}個のチャンクを保存")
    
    def query(self, question: str, n_results: int = None) -> List[Dict]:
        """
        質問に対して類似度の高い情報を検索します
        
        Args:
            question: 質問文
            n_results: 返す結果の数（デフォルトは設定値を使用）
            
        Returns:
            検索結果のリスト（各要素は {'text': str, 'score': float}）
        """
        if n_results is None:
            n_results = MAX_SEARCH_RESULTS
        
        # 質問をベクトル化
        query_embedding = self.embedder.encode([question])[0]
        
        # ChromaDBで検索
        results = self.collection.query(
            query_embeddings=[query_embedding.tolist()],
            n_results=n_results
        )
        
        # 結果を整形
        answer_list = []
        if results['documents'] and len(results['documents'][0]) > 0:
            for i, doc in enumerate(results['documents'][0]):
                # 距離（距離が小さいほど類似度が高い）
                distance = results['distances'][0][i] if 'distances' in results else 0.0
                # 類似度スコアに変換（距離が小さいほどスコアが高い）
                score = 1.0 / (1.0 + distance)
                
                answer_list.append({
                    'text': doc,
                    'score': score,
                    'distance': distance
                })
        
        return answer_list
    
    def get_answer(self, question: str) -> str:
        """
        質問に対して回答を生成します
        
        Args:
            question: 質問文
            
        Returns:
            回答文
        """
        results = self.query(question)
        
        if not results:
            return "申し訳ございませんが、該当する情報が見つかりませんでした。"
        
        # 最も関連性の高い結果を返す
        best_result = results[0]
        
        # 複数の結果がある場合は、それらをまとめて返す
        if len(results) > 1:
            answer_parts = [f"**関連情報 {i+1}:**\n{result['text']}\n" for i, result in enumerate(results[:3])]
            return "\n---\n".join(answer_parts)
        else:
            return best_result['text']

