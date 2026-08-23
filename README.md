# AI Agent 智慧客服協作系統

這是一個適合學生專題展示的 Multi-Agent AI 智慧客服網站。FastAPI 同時提供現有 HTML/CSS/JavaScript 介面與後端 API，使用者只要開啟網站、輸入問題，就能看到三個 Agent 依序協作。

## 系統架構

```text
使用者瀏覽器 → FastAPI → 分類 Agent → 搜尋 Agent → 回答 Agent → 客服回答
```

部署時只需要一個 Render Web Service，不需要資料庫或向量資料庫。

## Agent 說明

1. **分類 Agent**：整理使用者問題，輸出問題類型、摘要與關鍵字。
2. **搜尋 Agent**：使用原始問題、分類與上一輪 Context，從 58 筆 FAQ 選出 Top 3。
3. **回答 Agent**：以最高分 FAQ 為主要答案，整理成 2～4 個步驟；其餘候選只用來判斷是否需要追問，不會全部拼接到回答。

## Agent Pipeline

本專案固定使用免費的 **Demo Mode**，不呼叫 OpenAI API，也不需要 API Key。分類結果會成為搜尋 Agent 的 Context；搜尋結果再交給回答 Agent 整理。流程位於 `app.py` 的 `run_pipeline()`。

搜尋分數綜合關鍵字、aliases、部分字串、雙字組重疊與 Python `difflib.SequenceMatcher` 相似度。分數低於門檻時不會硬套 FAQ：第一次會追問設備或錯誤資訊，下一輪會帶入前一個問題重新搜尋。一般聊天或非客服問題則會顯示服務範圍提示。

若第一名明顯較相關，回答 Agent 只整理第一名的處理方式；若同分類候選分數接近或問題使用「怪怪的」「有問題」等模糊說法，則先提供共同檢查，再詢問具體症狀。

常見 FAQ 可直接設定 `follow_up`，讓回答 Agent 依最高分 FAQ 提出最有診斷價值的下一個問題；沒有設定時會使用分類型通用追問。簡單的 Context 規則表也能根據上一輪問題與本輪補充內容，繼續縮小可能原因。

目前 10 個常見問題另有 `diagnostic_steps`。前端會把不含敏感資訊的 Conversation State 傳回後端，其中記錄原始問題、目前 FAQ、已提供步驟、已問問題、最新回答與診斷階段。回答 Agent 每輪只取下一個尚未提供的步驟；清除聊天時會一併清除整份狀態。

## Windows 本機安裝

需要 Python 3.10 以上版本。在專案資料夾開啟 PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

若 PowerShell 阻擋啟用腳本，也可直接使用 `.\.venv\Scripts\python.exe` 執行後續指令。

## 啟動方式

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

瀏覽器開啟：<http://127.0.0.1:8000>

## 測試

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

測試包含精確與模糊搜尋、同義詞、錯字、Top 3、追問 Context、非客服問題、fallback、Rate Limit 與輸入限制。

## 安全機制

- 問題不能為空白，整理後最多 300 字。
- 同一來源每 60 秒最多呼叫聊天 API 10 次。
- 固定 Demo Mode，不讀取或呼叫任何 OpenAI API。

此 Rate Limit 使用單一程序記憶體，適合學生 Demo 和單一 Render instance；服務重新啟動後會重新計數。

## GitHub

Push 前請執行 `git status` 與 `git diff --cached`，確認 `.env*`、API Key、Token、Password、Python cache 與測試暫存檔都沒有 staged。

## Render 部署

專案已包含 `render.yaml`。連接 GitHub repository 後，Render 使用：

- Build Command：`pip install -r requirements.txt`
- Start Command：`uvicorn app:app --host 0.0.0.0 --port $PORT`
- Health Check：`/api/status`
- Environment Variables：不需要額外設定

部署完成後，其他使用者只需要公開網址與瀏覽器；不需要 Python、GitHub 帳號或自己的 API Key。

## 專案檔案

```text
b1443009/
├─ app.py             # FastAPI、Agent Pipeline、FAQ、Rate Limit
├─ faq_data.py        # 58 筆本地 FAQ、關鍵字與 aliases
├─ index.html         # 現有網頁結構
├─ style.css          # 明暗主題與響應式 UI
├─ script.js          # 聊天、動畫、主題與 API 串接
├─ test_app.py        # Demo Mode 核心測試
├─ requirements.txt   # Python 套件
├─ render.yaml        # Render Blueprint
├─ .gitignore         # Secret 與暫存檔忽略規則
└─ README.md
```

原有的 `p1-1.cpp` 至 `p4-1.cpp` 與本網站無關，因此保持原樣。
