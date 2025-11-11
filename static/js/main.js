/**
 * ナレッジ統合Q&AシステムのフロントエンドJavaScript
 */

// DOM要素の取得
const questionInput = document.getElementById('questionInput');
const sendBtn = document.getElementById('sendBtn');
const chatMessages = document.getElementById('chatMessages');
const integrateBtn = document.getElementById('integrateBtn');
const refreshBtn = document.getElementById('refreshBtn');
const knowledgeContent = document.getElementById('knowledgeContent');
const loadingOverlay = document.getElementById('loadingOverlay');
const dropZone = document.getElementById('dropZone');
const fileInput = document.getElementById('fileInput');

// ナレッジベースを読み込む
async function loadKnowledgeBase() {
    try {
        const response = await fetch('/api/knowledge');
        if (response.ok) {
            const text = await response.text();
            // MarkdownをHTMLに変換（簡易版）
            const html = convertMarkdownToHTML(text);
            knowledgeContent.innerHTML = html;
        } else {
            knowledgeContent.innerHTML = '<p class="loading-message">統合ナレッジベースが見つかりません。まず「ナレッジ統合」を実行してください。</p>';
        }
    } catch (error) {
        console.error('ナレッジベースの読み込みエラー:', error);
        knowledgeContent.innerHTML = '<p class="loading-message">エラーが発生しました: ' + error.message + '</p>';
    }
}

// MarkdownをHTMLに変換（簡易版）
function convertMarkdownToHTML(markdown) {
    let html = markdown;
    
    // コードブロックを先に処理（他の変換の影響を受けないように）
    const codeBlocks = [];
    html = html.replace(/```([\s\S]*?)```/g, (match, code) => {
        const id = `CODE_BLOCK_${codeBlocks.length}`;
        codeBlocks.push({ id, code });
        return id;
    });
    
    // インラインコードを保護
    const inlineCodes = [];
    html = html.replace(/`([^`\n]+)`/g, (match, code) => {
        const id = `INLINE_CODE_${inlineCodes.length}`;
        inlineCodes.push({ id, code });
        return id;
    });
    
    // 見出し
    html = html.replace(/^### (.*$)/gim, '<h3>$1</h3>');
    html = html.replace(/^## (.*$)/gim, '<h2>$1</h2>');
    html = html.replace(/^# (.*$)/gim, '<h1>$1</h1>');
    
    // 太字
    html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    
    // リスト
    html = html.replace(/^\- (.*$)/gim, '<li>$1</li>');
    html = html.replace(/(<li>.*<\/li>)/s, '<ul>$1</ul>');
    
    // 区切り線
    html = html.replace(/^---$/gim, '<hr>');
    
    // コードブロックを復元
    codeBlocks.forEach(({ id, code }) => {
        html = html.replace(id, `<pre><code>${escapeHtml(code)}</code></pre>`);
    });
    
    // インラインコードを復元
    inlineCodes.forEach(({ id, code }) => {
        html = html.replace(id, `<code>${escapeHtml(code)}</code>`);
    });
    
    // 段落
    html = html.split('\n\n').map(para => {
        para = para.trim();
        if (para && !para.match(/^<[hul]/) && !para.match(/^<pre/) && !para.match(/^<hr/)) {
            return '<p>' + para + '</p>';
        }
        return para;
    }).join('\n');
    
    // 改行を<br>に変換
    html = html.replace(/\n/g, '<br>');
    
    return html;
}

// HTMLエスケープ
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// 質問を送信
async function sendQuestion() {
    const question = questionInput.value.trim();
    if (!question) {
        return;
    }
    
    // ユーザーのメッセージを表示
    addMessage(question, 'user');
    questionInput.value = '';
    
    // ローディング表示
    const loadingMessage = addMessage('考え中...', 'bot');
    
    try {
        const response = await fetch('/api/query', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ question: question })
        });
        
        if (!response.ok) {
            throw new Error('サーバーエラー: ' + response.status);
        }
        
        const data = await response.json();
        
        // ローディングメッセージを削除
        loadingMessage.remove();
        
        // 回答を表示
        addMessage(data.answer, 'bot');
        
        // 関連情報がある場合は表示
        if (data.sources && data.sources.length > 1) {
            let sourcesText = '\n\n**関連情報:**\n';
            data.sources.forEach((source, index) => {
                sourcesText += `${index + 1}. ${source.text}\n`;
            });
            addMessage(sourcesText, 'bot');
        }
        
    } catch (error) {
        loadingMessage.remove();
        addMessage('エラーが発生しました: ' + error.message, 'bot');
        console.error('質問送信エラー:', error);
    }
}

// メッセージを追加
function addMessage(text, type) {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${type}-message`;
    
    const contentDiv = document.createElement('div');
    contentDiv.className = 'message-content';
    
    // MarkdownをHTMLに変換して表示
    contentDiv.innerHTML = convertMarkdownToHTML(text);
    
    messageDiv.appendChild(contentDiv);
    chatMessages.appendChild(messageDiv);
    
    // スクロールを最下部に
    chatMessages.scrollTop = chatMessages.scrollHeight;
    
    return messageDiv;
}

// ナレッジ統合を実行
async function integrateKnowledge() {
    showLoading('ナレッジを統合中...');
    
    try {
        const response = await fetch('/api/integrate', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            }
        });
        
        if (!response.ok) {
            throw new Error('サーバーエラー: ' + response.status);
        }
        
        const data = await response.json();
        
        hideLoading();
        
        // 成功メッセージを表示
        addMessage('✅ ' + data.message, 'bot');
        
        // ナレッジベースを再読み込み
        await loadKnowledgeBase();
        
    } catch (error) {
        hideLoading();
        addMessage('❌ エラーが発生しました: ' + error.message, 'bot');
        console.error('統合エラー:', error);
    }
}

// ローディング表示
function showLoading(message) {
    if (loadingOverlay) {
        const messageEl = loadingOverlay.querySelector('p');
        if (messageEl) {
            messageEl.textContent = message || '処理中...';
        }
        loadingOverlay.style.display = 'flex';
    }
}

// ローディング非表示
function hideLoading() {
    if (loadingOverlay) {
        loadingOverlay.style.display = 'none';
    }
}

// イベントリスナーの設定
sendBtn.addEventListener('click', sendQuestion);
integrateBtn.addEventListener('click', integrateKnowledge);
refreshBtn.addEventListener('click', loadKnowledgeBase);

// Enterキーで送信
questionInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        sendQuestion();
    }
});

// ファイルアップロード処理
async function uploadFiles(files) {
    const formData = new FormData();
    for (let file of files) {
        formData.append('files', file);
    }
    
    showLoading('ファイルをアップロード中...');
    
    try {
        const response = await fetch('/api/upload', {
            method: 'POST',
            body: formData
        });
        
        if (!response.ok) {
            throw new Error('アップロードエラー: ' + response.status);
        }
        
        const data = await response.json();
        hideLoading();
        
        // 成功メッセージを表示
        addMessage('✅ ' + data.message + ` (${data.uploaded_count}個のファイル)`, 'bot');
        
        // ナレッジ統合を自動実行
        await integrateKnowledge();
        
    } catch (error) {
        hideLoading();
        addMessage('❌ エラーが発生しました: ' + error.message, 'bot');
        console.error('アップロードエラー:', error);
    }
}

// ドラッグ&ドロップイベントの設定
function setupDragAndDrop() {
    if (!dropZone || !fileInput) {
        console.error('ドラッグ&ドロップ要素が見つかりません');
        return;
    }

    dropZone.addEventListener('click', () => {
        fileInput.click();
    });

    fileInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            uploadFiles(Array.from(e.target.files));
        }
    });

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.add('drag-over');
    });

    dropZone.addEventListener('dragleave', (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.remove('drag-over');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.remove('drag-over');
        
        const files = Array.from(e.dataTransfer.files).filter(file => {
            const ext = file.name.split('.').pop().toLowerCase();
            return ext === 'json' || ext === 'md';
        });
        
        if (files.length > 0) {
            uploadFiles(files);
        } else {
            addMessage('❌ JSONまたはMDファイルを選択してください。', 'bot');
        }
    });
}

// ページ読み込み時にナレッジベースを読み込む
window.addEventListener('DOMContentLoaded', () => {
    loadKnowledgeBase();
    setupDragAndDrop();
});

