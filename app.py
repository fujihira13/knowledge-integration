"""
FastAPIアプリケーション
ナレッジ統合Q&AシステムのWeb APIサーバー
"""
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pathlib import Path
import os

from knowledge_tool.knowledge_integrator import integrate_knowledge
from knowledge_tool.qa_system import QASystem
from knowledge_tool.config import OUTPUT_MD_FILE

# FastAPIアプリケーションを初期化
app = FastAPI(title="ナレッジ統合Q&Aシステム")

# CORS設定（フロントエンドからのアクセスを許可）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静的ファイルのマウント
static_dir = Path(__file__).parent / "static"
templates_dir = Path(__file__).parent / "templates"

if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Q&Aシステムのインスタンス（グローバル変数として保持）
qa_system = None


def get_qa_system():
    """Q&Aシステムのインスタンスを取得（必要に応じて初期化）"""
    global qa_system
    if qa_system is None:
        qa_system = QASystem()
        # 統合ナレッジベースが存在する場合は読み込み
        if OUTPUT_MD_FILE.exists():
            try:
                qa_system.update_knowledge_base()
            except Exception as e:
                print(f"警告: ナレッジベースの読み込みに失敗しました: {e}")
    return qa_system


# リクエスト/レスポンスモデル
class QueryRequest(BaseModel):
    """質問リクエストモデル"""
    question: str


class QueryResponse(BaseModel):
    """質問レスポンスモデル"""
    answer: str
    sources: list = []


class IntegrateResponse(BaseModel):
    """統合レスポンスモデル"""
    message: str
    file_path: str


# ルートエンドポイント
@app.get("/", response_class=HTMLResponse)
async def read_root():
    """メインページを返す"""
    index_file = templates_dir / "index.html"
    if index_file.exists():
        with open(index_file, 'r', encoding='utf-8') as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>ナレッジ統合Q&Aシステム</h1><p>index.htmlが見つかりません。</p>")


# APIエンドポイント
@app.post("/api/integrate", response_model=IntegrateResponse)
async def integrate():
    """
    ナレッジを統合します
    プロジェクトフォルダからJSONとMDファイルを読み込み、統合ナレッジベースを生成します
    """
    try:
        file_path = integrate_knowledge()
        
        # Q&Aシステムのナレッジベースを更新
        qa = get_qa_system()
        qa.update_knowledge_base()
        
        return IntegrateResponse(
            message="ナレッジの統合が完了しました",
            file_path=file_path
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"統合エラー: {str(e)}")


@app.post("/api/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    """
    質問に対して回答を取得します
    
    Args:
        request: 質問リクエスト
        
    Returns:
        回答と関連情報
    """
    try:
        qa = get_qa_system()
        
        # 質問に対して検索
        results = qa.query(request.question)
        
        if not results:
            return QueryResponse(
                answer="申し訳ございませんが、該当する情報が見つかりませんでした。",
                sources=[]
            )
        
        # 最も関連性の高い結果を回答として使用
        answer = results[0]['text']
        
        # 関連情報のリストを作成
        sources = [
            {
                'text': result['text'][:200] + "..." if len(result['text']) > 200 else result['text'],
                'score': round(result['score'], 3)
            }
            for result in results[:3]
        ]
        
        return QueryResponse(
            answer=answer,
            sources=sources
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"検索エラー: {str(e)}")


@app.get("/api/knowledge")
async def get_knowledge():
    """
    統合ナレッジベースの内容を取得します
    """
    if not OUTPUT_MD_FILE.exists():
        raise HTTPException(status_code=404, detail="統合ナレッジベースが見つかりません")
    
    return FileResponse(
        path=str(OUTPUT_MD_FILE),
        media_type="text/markdown",
        filename="統合ナレッジベース.md"
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)

