"""
データ統合モジュール
プロジェクトフォルダからJSONとMDファイルを読み込み、統合ナレッジベースを作成します
"""
import json
import re
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Tuple
from knowledge_tool.config import PROJECT_A_DIR, PROJECT_B_DIR, OUTPUT_MD_FILE


def extract_qa_pairs(json_data: List[Dict]) -> List[Dict]:
    """
    JSONデータから質問と回答のペアを抽出します
    
    Args:
        json_data: チャット履歴のJSONデータ
        
    Returns:
        質問と回答のペアのリスト
    """
    qa_pairs = []
    
    # 質問パターン（疑問符を含む、または特定の疑問詞で始まる）
    question_patterns = [
        r'.*\?',  # 疑問符で終わる
        r'^(何|どう|なぜ|どこ|いつ|誰|どの|どれ|どちら).*',  # 疑問詞で始まる
        r'.*(ですか|でしょうか|ますか|でしょうか|でしょうか|か？|か\?|か？).*',  # 丁寧な疑問形
        r'.*(どうすれば|どうしたら|方法|やり方|手順).*',  # 方法を尋ねる表現
    ]
    
    i = 0
    while i < len(json_data):
        message = json_data[i].get('message', '')
        name = json_data[i].get('name', '')
        time = json_data[i].get('Time', '')
        
        # 質問かどうかを判定
        is_question = any(re.match(pattern, message) for pattern in question_patterns)
        
        if is_question:
            # 次のメッセージが回答の可能性がある
            answer = None
            answer_name = None
            answer_time = None
            
            # 次の1-3メッセージを確認して回答を探す
            for j in range(i + 1, min(i + 4, len(json_data))):
                next_message = json_data[j].get('message', '')
                # 質問でない場合、回答として扱う
                next_is_question = any(re.match(pattern, next_message) for pattern in question_patterns)
                # 挨拶や短いメッセージは除外
                greetings = ['こんにちは', 'おはよう', 'こんばんは', 'ありがとう', 'どうも']
                is_greeting = any(greeting in next_message for greeting in greetings)
                
                if not next_is_question and not is_greeting and len(next_message) > 15:  # 短すぎるメッセージは除外
                    answer = next_message
                    answer_name = json_data[j].get('name', '')
                    answer_time = json_data[j].get('Time', '')
                    break
            
            if answer:
                qa_pairs.append({
                    'question': message,
                    'answer': answer,
                    'question_author': name,
                    'answer_author': answer_name,
                    'question_time': time,
                    'answer_time': answer_time
                })
        
        i += 1
    
    return qa_pairs


def load_project_data(project_dir: Path) -> Tuple[List[Dict], List[str]]:
    """
    プロジェクトフォルダからJSONとMDファイルを読み込みます
    
    Args:
        project_dir: プロジェクトフォルダのパス
        
    Returns:
        (QAペアのリスト, MDファイルの内容リスト)のタプル
    """
    qa_pairs = []
    md_contents = []
    
    if not project_dir.exists():
        return qa_pairs, md_contents
    
    # JSONファイルを検索
    json_files = list(project_dir.glob("*.json"))
    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                json_data = json.load(f)
                pairs = extract_qa_pairs(json_data)
                qa_pairs.extend(pairs)
        except Exception as e:
            print(f"警告: {json_file} の読み込みに失敗しました: {e}")
    
    # MDファイルを検索
    md_files = list(project_dir.glob("*.md"))
    for md_file in md_files:
        try:
            with open(md_file, 'r', encoding='utf-8') as f:
                content = f.read()
                md_contents.append({
                    'filename': md_file.name,
                    'content': content
                })
        except Exception as e:
            print(f"警告: {md_file} の読み込みに失敗しました: {e}")
    
    return qa_pairs, md_contents


def merge_knowledge() -> str:
    """
    全プロジェクトのデータを統合して、統合ナレッジベースのMDファイルを生成します
    
    Returns:
        統合されたMDファイルの内容
    """
    all_qa_pairs = []
    all_md_contents = []
    
    # Aプロジェクトのデータを読み込み
    qa_a, md_a = load_project_data(PROJECT_A_DIR)
    all_qa_pairs.extend([(pair, 'Aプロジェクト') for pair in qa_a])
    all_md_contents.extend([(content, 'Aプロジェクト') for content in md_a])
    
    # Bプロジェクトのデータを読み込み
    qa_b, md_b = load_project_data(PROJECT_B_DIR)
    all_qa_pairs.extend([(pair, 'Bプロジェクト') for pair in qa_b])
    all_md_contents.extend([(content, 'Bプロジェクト') for content in md_b])
    
    # 統合MDファイルの内容を生成
    md_lines = []
    md_lines.append("# 統合ナレッジベース\n")
    md_lines.append(f"最終更新日時: {datetime.now().strftime('%Y年%m月%d日 %H:%M:%S')}\n")
    md_lines.append("\n---\n")
    
    # 手順書セクション
    md_lines.append("\n## 📚 手順書\n")
    for md_content, project_name in all_md_contents:
        md_lines.append(f"\n### {project_name} - {md_content['filename']}\n")
        md_lines.append(md_content['content'])
        md_lines.append("\n---\n")
    
    # Q&Aセクション
    md_lines.append("\n## ❓ Q&A（チャット履歴より）\n")
    
    # 重複排除: 同じ質問がある場合は最新のものを優先
    seen_questions = {}
    for qa_pair, project_name in all_qa_pairs:
        question = qa_pair['question']
        # 質問の簡易ハッシュ（最初の50文字）で重複判定
        question_key = question[:50]
        
        if question_key not in seen_questions:
            seen_questions[question_key] = (qa_pair, project_name)
        else:
            # 既存のものより新しい場合は置き換え
            existing_time = seen_questions[question_key][0].get('question_time', '')
            new_time = qa_pair.get('question_time', '')
            if new_time > existing_time:
                seen_questions[question_key] = (qa_pair, project_name)
    
    # Q&Aを時系列でソート
    sorted_qa = sorted(
        seen_questions.values(),
        key=lambda x: x[0].get('question_time', ''),
        reverse=True
    )
    
    for qa_pair, project_name in sorted_qa:
        md_lines.append(f"\n### {project_name}\n")
        md_lines.append(f"**質問者**: {qa_pair['question_author']} ({qa_pair['question_time']})\n")
        md_lines.append(f"**質問**: {qa_pair['question']}\n\n")
        md_lines.append(f"**回答者**: {qa_pair['answer_author']} ({qa_pair['answer_time']})\n")
        md_lines.append(f"**回答**: {qa_pair['answer']}\n")
        md_lines.append("\n---\n")
    
    return ''.join(md_lines)


def integrate_knowledge() -> str:
    """
    ナレッジを統合してファイルに保存します
    
    Returns:
        統合されたMDファイルのパス
    """
    # 統合ナレッジベースを生成
    merged_content = merge_knowledge()
    
    # ファイルに保存
    OUTPUT_MD_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_MD_FILE, 'w', encoding='utf-8') as f:
        f.write(merged_content)
    
    print(f"統合ナレッジベースを生成しました: {OUTPUT_MD_FILE}")
    return str(OUTPUT_MD_FILE)

