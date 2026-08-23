"""AI Service Team - FastAPI 與簡單 Multi-Agent Pipeline。"""

from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parent
MAX_QUESTION_LENGTH = 300
RATE_LIMIT_REQUESTS = 10
RATE_LIMIT_WINDOW_SECONDS = 60

FAQ_DATA = [
    {
        "category": "設備故障",
        "title": "印表機紅燈",
        "keywords": ["印表機", "列印", "紅燈", "卡紙", "墨水"],
        "content": "可能是卡紙、墨水不足或上蓋未關閉。請檢查紙張、墨水存量與上蓋。",
    },
    {
        "category": "帳號問題",
        "title": "無法登入",
        "keywords": ["登入", "帳號", "密碼", "忘記密碼", "登不進去"],
        "content": "請確認帳號密碼、重新登入；若仍失敗，請使用忘記密碼功能重設密碼。",
    },
    {
        "category": "設備故障",
        "title": "設備無法開機",
        "keywords": ["開機", "電源", "插座", "沒反應", "無法啟動"],
        "content": "請確認電源線與插座，改用其他插座測試，並嘗試重新啟動設備。",
    },
    {
        "category": "連線問題",
        "title": "網路無法連線",
        "keywords": ["網路", "wifi", "wi-fi", "連線", "上網", "斷線"],
        "content": "請確認 Wi-Fi 已開啟、重新連線，並嘗試重新啟動路由器與設備。",
    },
]


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)


class Classification(BaseModel):
    category: str
    summary: str
    keywords: list[str]


class SearchResult(BaseModel):
    title: str
    content: str
    matched_count: int


class ChatResponse(BaseModel):
    mode: str
    classification: Classification
    search: SearchResult
    answer: str


app = FastAPI(title="AI Service Team", version="1.0.0")

request_history: dict[str, deque[float]] = defaultdict(deque)


def normalize_question(question: str) -> str:
    cleaned = re.sub(r"\s+", " ", question).strip()
    if not cleaned:
        raise HTTPException(status_code=422, detail="問題不能是空白。")
    if len(cleaned) > MAX_QUESTION_LENGTH:
        raise HTTPException(status_code=422, detail=f"問題不能超過 {MAX_QUESTION_LENGTH} 個字。")
    return cleaned


def check_rate_limit(client_ip: str) -> None:
    now = time.monotonic()
    history = request_history[client_ip]
    while history and now - history[0] >= RATE_LIMIT_WINDOW_SECONDS:
        history.popleft()
    if len(history) >= RATE_LIMIT_REQUESTS:
        raise HTTPException(status_code=429, detail="請求過於頻繁，請稍後再試。")
    history.append(now)


def demo_classify(question: str) -> Classification:
    normalized = question.lower()
    best_faq = max(
        FAQ_DATA,
        key=lambda faq: sum(keyword.lower() in normalized for keyword in faq["keywords"]),
    )
    score = sum(keyword.lower() in normalized for keyword in best_faq["keywords"])
    if score == 0:
        return Classification(category="其他問題", summary=question[:60], keywords=[])
    keywords = [keyword for keyword in best_faq["keywords"] if keyword.lower() in normalized]
    return Classification(category=best_faq["category"], summary=question[:60], keywords=keywords[:5])


def search_faq(question: str, classification: Classification) -> SearchResult:
    search_text = " ".join([question, classification.category, classification.summary, *classification.keywords]).lower()
    scored = []
    for faq in FAQ_DATA:
        score = sum(search_text.count(keyword.lower()) for keyword in faq["keywords"])
        if faq["category"] == classification.category:
            score += 1
        scored.append((score, faq))
    score, best_faq = max(scored, key=lambda item: item[0])
    if score <= 0:
        return SearchResult(title="尚無相符 FAQ", content="目前資料不足，建議聯絡真人客服。", matched_count=0)
    return SearchResult(title=best_faq["title"], content=best_faq["content"], matched_count=1)


def demo_answer(classification: Classification, search: SearchResult) -> str:
    if search.matched_count == 0:
        return "目前資料不足，建議聯絡真人客服。"
    return f"【{classification.category}】\n{search.content} 若完成以上步驟後仍無法解決，建議聯絡真人客服進一步檢查。"


async def run_pipeline(question: str) -> ChatResponse:
    classification = demo_classify(question)
    search = search_faq(question, classification)
    return ChatResponse(
        mode="demo",
        classification=classification,
        search=search,
        answer=demo_answer(classification, search),
    )


@app.get("/api/status")
async def api_status() -> dict[str, str]:
    return {"mode": "demo"}


@app.post("/api/chat", response_model=ChatResponse)
async def api_chat(payload: ChatRequest, request: Request) -> ChatResponse:
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(client_ip)
    question = normalize_question(payload.question)
    return await run_pipeline(question)


@app.get("/", include_in_schema=False)
async def homepage() -> FileResponse:
    return FileResponse(BASE_DIR / "index.html")


@app.get("/{filename}", include_in_schema=False)
async def static_file(filename: str) -> FileResponse:
    if filename not in {"style.css", "script.js"}:
        raise HTTPException(status_code=404, detail="找不到頁面。")
    return FileResponse(BASE_DIR / filename)
