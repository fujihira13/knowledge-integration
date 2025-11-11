"""
FastAPIアプリケーション
ナレッジ統合Q&AシステムのWeb APIサーバー
"""
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pathlib import Path
import os
import shutil
import re

from knowledge_tool.knowledge_integrator import integrate_knowledge
from knowledge_tool.qa_system import QASystem
from knowledge_tool.config import OUTPUT_MD_FILE, PROJECT_A_DIR, PROJECT_B_DIR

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


class UploadResponse(BaseModel):
    """アップロードレスポンスモデル"""
    message: str
    uploaded_count: int
    files: list = []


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
        results = qa.query(request.question, n_results=5)
        
        if not results:
            return QueryResponse(
                answer="申し訳ございませんが、該当する情報が見つかりませんでした。",
                sources=[]
            )
        
        # デバッグ用：検索結果をログに出力
        print(f"\n=== 質問: {request.question} ===")
        for i, result in enumerate(results[:3]):
            print(f"結果 {i+1} (スコア: {result['score']:.3f}):")
            print(result['text'][:200] + "...")
        
        # 複数の検索結果を統合して、より分かりやすい回答を生成
        # まず、Q&A形式の回答を探す（質問に関連するキーワードを含むものを優先）
        qa_answer = None
        question_keywords = request.question.lower()
        
        # Q&A形式の回答を探す（質問のキーワードを含むものを優先）
        for result in results:
            if '**回答**:' in result['text']:
                # 質問のキーワードが回答に含まれているか確認
                result_lower = result['text'].lower()
                if any(keyword in result_lower for keyword in question_keywords.split() if len(keyword) > 2):
                    qa_answer = extract_qa_answer(result['text'])
                    if qa_answer:
                        print(f"Q&A形式の回答を発見（キーワード一致）: {qa_answer[:100]}...")
                        break
        
        # キーワード一致がない場合は、最初のQ&A形式の回答を使用
        if not qa_answer:
            for result in results:
                if '**回答**:' in result['text']:
                    qa_answer = extract_qa_answer(result['text'])
                    if qa_answer:
                        print(f"Q&A形式の回答を発見: {qa_answer[:100]}...")
                        break
        
        # Q&A形式の回答が見つかった場合はそれを使用、なければ手順書から回答を生成
        if qa_answer:
            answer = qa_answer
        else:
            answer = format_answer(results, request.question)
            print(f"手順書からの回答: {answer[:100]}...")
        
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
        print(f"エラー: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"検索エラー: {str(e)}")


def extract_qa_answer(text: str) -> str:
    """
    Q&A形式のテキストから回答部分を抽出します
    
    Args:
        text: Q&A形式のテキスト
        
    Returns:
        抽出された回答文（見つからない場合はNone）
    """
    if '**回答**:' not in text:
        return None
    
    # 回答部分を抽出
    answer_match = text.split('**回答**:')
    if len(answer_match) < 2:
        return None
    
    answer_text = answer_match[1]
    
    # 次のセクション（---や次の見出し）までを取得
    lines = answer_text.split('\n')
    answer_lines = []
    
    for line in lines:
        # 次の見出し（### で始まる行）が来たら終了
        if line.strip().startswith('###') and len(answer_lines) > 0:
            break
        # ---で区切られる場合は終了
        if line.strip() == '---' and len(answer_lines) > 0:
            break
        answer_lines.append(line)
    
    answer_text = '\n'.join(answer_lines).strip()
    
    # 不要な情報を削除
    answer_text = re.sub(r'^\*\*質問者\*\*:.*$', '', answer_text, flags=re.MULTILINE)
    answer_text = re.sub(r'^\*\*質問\*\*:.*$', '', answer_text, flags=re.MULTILINE)
    answer_text = re.sub(r'^\*\*回答者\*\*:.*$', '', answer_text, flags=re.MULTILINE)
    answer_text = re.sub(r'^\*\*関連情報\*\*:.*$', '', answer_text, flags=re.MULTILINE)
    answer_text = re.sub(r'^\d+\.\s*##.*$', '', answer_text, flags=re.MULTILINE)
    answer_text = re.sub(r'^### .+$', '', answer_text, flags=re.MULTILINE)
    
    # 空行を整理
    answer_text = re.sub(r'\n{3,}', '\n\n', answer_text)
    answer_text = answer_text.strip()
    
    return answer_text if answer_text else None


def format_answer(results: list, question: str) -> str:
    """
    検索結果を整形して、分かりやすい回答を生成します
    
    Args:
        results: 検索結果のリスト
        question: 質問文
        
    Returns:
        整形された回答文
    """
    if not results:
        return "申し訳ございませんが、該当する情報が見つかりませんでした。"
    
    # 最も関連性の高い結果を取得
    best_result = results[0]
    best_text = best_result['text']
    
    # Q&A形式の回答を抽出（質問者、回答者の情報がある場合）
    if '**質問者**' in best_text and '**回答**' in best_text:
        # Q&A形式から回答部分だけを抽出
        answer_match = best_text.split('**回答**:')
        if len(answer_match) > 1:
            # 回答部分を取得（---で区切られる前まで、または次の見出しまで）
            answer_text = answer_match[1]
            
            # 次のセクション（---や見出し）までを取得
            # まず---で分割
            answer_parts = answer_text.split('\n---')
            answer_text = answer_parts[0]
            
            # 次の見出し（### で始まる行）までを取得
            lines = answer_text.split('\n')
            answer_lines = []
            for line in lines:
                # 次の見出しが来たら終了
                if line.strip().startswith('###') and len(answer_lines) > 0:
                    break
                answer_lines.append(line)
            
            answer_text = '\n'.join(answer_lines).strip()
            
            # 見出しや不要な情報を削除
            answer_text = re.sub(r'^### .+$', '', answer_text, flags=re.MULTILINE)
            answer_text = re.sub(r'^\*\*質問者\*\*:.*$', '', answer_text, flags=re.MULTILINE)
            answer_text = re.sub(r'^\*\*質問\*\*:.*$', '', answer_text, flags=re.MULTILINE)
            answer_text = re.sub(r'^\*\*回答者\*\*:.*$', '', answer_text, flags=re.MULTILINE)
            answer_text = re.sub(r'^\*\*関連情報\*\*:.*$', '', answer_text, flags=re.MULTILINE)
            answer_text = re.sub(r'^\d+\.\s*##.*$', '', answer_text, flags=re.MULTILINE)
            answer_text = answer_text.strip()
            
            if answer_text:
                return answer_text
    
    # 手順書からの回答の場合、見出しを整理
    if '##' in best_text or '###' in best_text:
        # 見出しを含む場合は、そのセクション全体を返す
        lines = best_text.split('\n')
        formatted_lines = []
        skip_until_content = False
        
        for line in lines:
            # 不要な見出しをスキップ
            if line.startswith('## 📚') or line.startswith('## ❓'):
                skip_until_content = True
                continue
            if skip_until_content and (line.startswith('###') or line.strip()):
                skip_until_content = False
            
            if not skip_until_content:
                formatted_lines.append(line)
        
        formatted_text = '\n'.join(formatted_lines).strip()
        if formatted_text:
            return formatted_text
    
    # その他の場合は、最初の結果をそのまま返す（ただし長すぎる場合は要約）
    if len(best_text) > 1000:
        # 長い場合は最初の部分と最後の部分を結合
        return best_text[:500] + "\n\n...（続きがあります）...\n\n" + best_text[-500:]
    
    return best_text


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


@app.post("/api/upload", response_model=UploadResponse)
async def upload_files(files: list[UploadFile] = File(...)):
    """
    ファイルをアップロードして、プロジェクトフォルダに保存します
    
    Args:
        files: アップロードするファイルのリスト
        
    Returns:
        アップロード結果
    """
    uploaded_files = []
    upload_dir = PROJECT_A_DIR  # デフォルトでAプロジェクトに保存
    
    try:
        # アップロードディレクトリが存在しない場合は作成
        upload_dir.mkdir(parents=True, exist_ok=True)
        
        for file in files:
            # ファイル拡張子をチェック
            file_ext = Path(file.filename).suffix.lower()
            if file_ext not in ['.json', '.md']:
                continue
            
            # ファイルを保存
            file_path = upload_dir / file.filename
            
            # 同名ファイルが存在する場合は上書き
            with open(file_path, 'wb') as f:
                shutil.copyfileobj(file.file, f)
            
            uploaded_files.append(file.filename)
        
        if not uploaded_files:
            raise HTTPException(status_code=400, detail="有効なファイル（JSONまたはMD）がありません")
        
        return UploadResponse(
            message=f"{len(uploaded_files)}個のファイルをアップロードしました",
            uploaded_count=len(uploaded_files),
            files=uploaded_files
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"アップロードエラー: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8003)

