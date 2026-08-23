"""AI Service Team：完全免費的 FastAPI Multi-Agent Demo。"""

from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from difflib import SequenceMatcher
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from faq_data import FAQ_DATA


BASE_DIR = Path(__file__).resolve().parent
MAX_QUESTION_LENGTH = 300
MAX_CONTEXT_LENGTH = 600
RATE_LIMIT_REQUESTS = 10
RATE_LIMIT_WINDOW_SECONDS = 60
SEARCH_THRESHOLD = 30.0
CONFIDENCE_THRESHOLD = 43.0

UNRELATED_MESSAGE = (
    "這個系統目前主要協助處理設備、帳號、網路與操作相關的客服問題。"
    "你可以告訴我遇到的設備或服務問題。"
)
INSUFFICIENT_MESSAGE = (
    "目前知識庫沒有足夠資料。你可以提供設備名稱、型號、錯誤訊息或目前發生的狀況，我會再幫你找找看。"
)

SUPPORT_TERMS = {
    "設備", "電腦", "手機", "印表機", "網路", "wifi", "wi-fi", "帳號", "密碼", "登入",
    "藍牙", "藍芽", "螢幕", "鍵盤", "滑鼠", "相機", "麥克風", "喇叭", "usb", "充電",
    "電源", "軟體", "程式", "系統", "更新", "檔案", "下載", "上傳", "安裝", "通知",
    "不能用", "沒反應", "錯誤", "故障", "壞了", "連不上", "打不開", "無法", "失敗",
}


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)
    context: str | None = Field(default=None, max_length=MAX_CONTEXT_LENGTH)


class Classification(BaseModel):
    category: str
    summary: str
    keywords: list[str]


class FAQMatch(BaseModel):
    category: str
    title: str
    answer: str
    score: float


class SearchResult(BaseModel):
    title: str
    matched_count: int
    results: list[FAQMatch]


class ChatResponse(BaseModel):
    mode: str = "demo"
    classification: Classification
    search: SearchResult
    answer: str
    needs_follow_up: bool = False
    conversation_context: str | None = None


app = FastAPI(title="AI Service Team", version="2.0.0")
request_history: dict[str, deque[float]] = defaultdict(deque)


def normalize_question(question: str) -> str:
    cleaned = re.sub(r"\s+", " ", question).strip()
    if not cleaned:
        raise HTTPException(status_code=422, detail="問題不能是空白。")
    if len(cleaned) > MAX_QUESTION_LENGTH:
        raise HTTPException(status_code=422, detail=f"問題不能超過 {MAX_QUESTION_LENGTH} 個字。")
    return cleaned


def normalize_text(text: str) -> str:
    """移除空白與標點，讓 WiFi、wi-fi、Wi Fi 等寫法更容易比較。"""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", text.lower())


def character_bigrams(text: str) -> set[str]:
    if len(text) < 2:
        return {text} if text else set()
    return {text[index : index + 2] for index in range(len(text) - 1)}


def similarity(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


def faq_score(query: str, faq: dict, category: str | None = None) -> float:
    """綜合片語命中、同義說法、部分字串、雙字組與字串相似度。"""
    normalized_query = normalize_text(query)
    title = normalize_text(faq["title"])
    keywords = [normalize_text(item) for item in faq["keywords"]]
    aliases = [normalize_text(item) for item in faq["aliases"]]
    candidates = [title, *keywords, *aliases]

    score = max((similarity(normalized_query, item) for item in candidates), default=0.0) * 38
    if title and (title in normalized_query or normalized_query in title):
        score += 34
    for keyword in keywords:
        if len(keyword) >= 2 and keyword in normalized_query:
            score += 13
        elif len(keyword) >= 2 and similarity(keyword, normalized_query) >= 0.72:
            score += 5
    for alias in aliases:
        if len(alias) >= 2 and (alias in normalized_query or normalized_query in alias):
            score += 29
            break

    query_bigrams = character_bigrams(normalized_query)
    faq_bigrams = character_bigrams("".join(candidates))
    if query_bigrams and faq_bigrams:
        score += 24 * len(query_bigrams & faq_bigrams) / len(query_bigrams | faq_bigrams)
    if category and category == faq["category"]:
        score += 6
    return round(min(score, 100.0), 2)


def demo_classify(question: str) -> Classification:
    ranked = sorted(
        ((faq_score(question, faq), faq) for faq in FAQ_DATA),
        key=lambda item: item[0],
        reverse=True,
    )
    best_score, best_faq = ranked[0]
    normalized = normalize_text(question)
    keywords = [
        keyword
        for keyword in best_faq["keywords"]
        if normalize_text(keyword) in normalized
    ][:5]
    category = best_faq["category"] if best_score >= 22 else "其他問題"
    return Classification(category=category, summary=question[:60], keywords=keywords)


def search_faq(question: str, classification: Classification, context: str = "") -> SearchResult:
    search_text = f"{context} {question}".strip()
    ranked = sorted(
        (
            FAQMatch(
                category=faq["category"],
                title=faq["title"],
                answer=faq["answer"],
                score=faq_score(search_text, faq, classification.category),
            )
            for faq in FAQ_DATA
        ),
        key=lambda item: item.score,
        reverse=True,
    )
    results = [item for item in ranked if item.score >= SEARCH_THRESHOLD][:3]
    return SearchResult(
        title=results[0].title if results else "尚無相符 FAQ",
        matched_count=len(results),
        results=results,
    )


def is_support_question(question: str, context: str = "") -> bool:
    normalized = normalize_text(f"{context} {question}")
    return any(normalize_text(term) in normalized for term in SUPPORT_TERMS)


def build_follow_up(classification: Classification) -> str:
    prompts = {
        "印表機": "可以告訴我印表機目前亮什麼燈，或畫面顯示什麼訊息嗎？",
        "網路": "請問是 Wi-Fi 還是網路線無法使用？其他設備可以上網嗎？",
        "電腦": "可以描述電腦是無法開機、畫面異常，還是操作速度很慢嗎？",
        "手機": "可以告訴我手機是無法開機、充電、連線，還是哪個功能不能使用嗎？",
        "帳號": "請問是忘記密碼、收不到驗證碼，還是登入時出現錯誤訊息？",
    }
    return prompts.get(
        classification.category,
        "可以告訴我是哪一種設備或服務嗎？另外是否有顯示錯誤訊息或錯誤代碼？",
    )


def build_answer(classification: Classification, search: SearchResult) -> str:
    top = search.results[0]
    alternatives = [result.title for result in search.results[1:] if result.category == top.category]
    opening = f"看起來較接近「{top.title}」"
    if alternatives:
        opening += f"，也可能和「{'、'.join(alternatives)}」有關"
    steps = [result.answer.rstrip("。") for result in search.results[:3]]
    numbered = "\n".join(f"{index}. {step}" for index, step in enumerate(steps, start=1))
    return (
        f"{opening}。你可以先依序確認：\n\n{numbered}\n\n"
        "如果仍然無法解決，可以告訴我設備型號與畫面上的錯誤訊息。"
    )


def build_context(previous: str, question: str) -> str:
    combined = f"{previous}；{question}" if previous else question
    return combined[-MAX_CONTEXT_LENGTH:]


async def run_pipeline(question: str, context: str = "") -> ChatResponse:
    question = normalize_question(question)
    context = context.strip()[:MAX_CONTEXT_LENGTH]
    combined = f"{context} {question}".strip()
    classification = demo_classify(combined)

    if not is_support_question(question, context):
        return ChatResponse(
            classification=classification,
            search=SearchResult(title="非客服問題", matched_count=0, results=[]),
            answer=UNRELATED_MESSAGE,
        )

    search = search_faq(question, classification, context)
    top_score = search.results[0].score if search.results else 0.0
    if top_score < CONFIDENCE_THRESHOLD:
        if not context:
            return ChatResponse(
                classification=classification,
                search=search,
                answer=build_follow_up(classification),
                needs_follow_up=True,
                conversation_context=build_context("", question),
            )
        return ChatResponse(
            classification=classification,
            search=search,
            answer=INSUFFICIENT_MESSAGE,
        )

    return ChatResponse(
        classification=classification,
        search=search,
        answer=build_answer(classification, search),
    )


def check_rate_limit(client_ip: str) -> None:
    now = time.monotonic()
    history = request_history[client_ip]
    while history and now - history[0] >= RATE_LIMIT_WINDOW_SECONDS:
        history.popleft()
    if len(history) >= RATE_LIMIT_REQUESTS:
        raise HTTPException(status_code=429, detail="請求過於頻繁，請稍後再試。")
    history.append(now)


@app.get("/api/status")
async def api_status() -> dict[str, str | int]:
    return {"mode": "demo", "faq_count": len(FAQ_DATA)}


@app.post("/api/chat", response_model=ChatResponse)
async def api_chat(payload: ChatRequest, request: Request) -> ChatResponse:
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(client_ip)
    return await run_pipeline(payload.question, payload.context or "")


@app.get("/", include_in_schema=False)
async def homepage() -> FileResponse:
    return FileResponse(BASE_DIR / "index.html")


@app.get("/{filename}", include_in_schema=False)
async def static_file(filename: str) -> FileResponse:
    if filename not in {"style.css", "script.js"}:
        raise HTTPException(status_code=404, detail="找不到頁面。")
    return FileResponse(BASE_DIR / filename)
