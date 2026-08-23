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
    "電源", "磁碟", "硬碟", "空間不足", "軟體", "程式", "系統", "更新", "檔案", "下載", "上傳", "安裝", "通知",
    "不能用", "沒反應", "錯誤", "故障", "壞了", "連不上", "打不開", "無法", "失敗",
}

GENERIC_FOLLOW_UPS = {
    "網路": "如果問題持續，可以告訴我其他設備是否也有相同情況嗎？",
    "印表機": "如果問題持續，可以告訴我印表機面板目前顯示什麼狀態嗎？",
    "電腦": "如果問題持續，可以告訴我是只有這個功能異常，還是整台電腦都受影響嗎？",
    "手機": "如果問題持續，可以告訴我重新啟動後是否有改善嗎？",
    "帳號": "如果問題持續，可以告訴我操作到哪一步時無法繼續嗎？",
}

# 後續回答若命中這些片語，可依上一輪 FAQ 繼續縮小問題範圍。
CONTEXT_FOLLOW_UP_RULES = {
    "網路速度很慢": [
        {
            "phrases": ("其他設備也很慢", "全部都很慢", "每台都很慢"),
            "question": "了解，其他設備也有相同情況。請問重新啟動路由器後，速度是否有改善？",
        }
    ]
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
    follow_up: str | None = None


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
                follow_up=faq.get("follow_up"),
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


def needs_disambiguation(question: str, search: SearchResult) -> bool:
    """候選相近或問法過於籠統時，先釐清症狀，不一次塞入多套答案。"""
    if len(search.results) < 2:
        return False
    top, second = search.results[:2]
    same_category = top.category == second.category
    close_scores = top.score - second.score <= 8
    vague_markers = ("怪怪", "有問題", "不能用", "不正常", "怪異", "壞了", "有狀況")
    vague_question = any(marker in question.lower() for marker in vague_markers)
    return same_category and (close_scores or vague_question)


def ambiguity_response(category: str) -> str:
    responses = {
        "網路": (
            "我們先做兩個基本檢查：\n\n"
            "1. 確認 Wi-Fi 或網路線已正確連接。\n"
            "2. 關閉再開啟網路功能，並觀察其他設備是否正常。\n\n"
            "請問是完全無法連線、網路速度很慢，還是會經常斷線？"
        ),
        "印表機": (
            "我們先做兩個基本檢查：\n\n"
            "1. 確認印表機已開機，USB 或 Wi-Fi 連線正常。\n"
            "2. 查看面板是否亮燈或顯示錯誤訊息。\n\n"
            "請問是完全無法列印、一直亮紅燈，還是有卡紙或列印不清楚？"
        ),
        "電腦": (
            "請先重新啟動電腦，並拔除不必要的外接設備。\n\n"
            "請問是無法開機、畫面卡住、速度很慢，還是哪個功能不能使用？"
        ),
        "手機": (
            "請先重新啟動手機，並確認電量與網路連線。\n\n"
            "請問是開機、充電、觸控、通話，還是哪個功能出現問題？"
        ),
    }
    return responses.get(
        category,
        "請先重新啟動設備並確認連線。可以再告訴我哪個功能不能使用，以及是否有錯誤訊息嗎？",
    )


def answer_steps(answer: str) -> list[str]:
    """將第一名 FAQ 整理為最多三個簡短步驟。"""
    parts = [part.strip() for part in re.split(r"[，；。]", answer) if part.strip()]
    steps: list[str] = []
    index = 0
    while index < len(parts) and len(steps) < 3:
        part = parts[index]
        if part.startswith(("若", "如果")) and index + 1 < len(parts):
            part = f"{part}，{parts[index + 1]}"
            index += 1
        part = re.sub(r"^並", "", part)
        steps.append(part)
        index += 1
    if len(steps) == 1:
        steps.append("完成後重新操作一次，確認問題是否改善")
    return steps


def diagnostic_follow_up(
    top: FAQMatch,
    classification: Classification,
    question: str,
    context: str,
) -> str:
    if context:
        normalized_question = normalize_text(question)
        for rule in CONTEXT_FOLLOW_UP_RULES.get(top.title, []):
            if any(normalize_text(phrase) in normalized_question for phrase in rule["phrases"]):
                return rule["question"]
    return top.follow_up or GENERIC_FOLLOW_UPS.get(
        classification.category,
        "如果問題持續，可以告訴我完成哪些步驟後仍出現什麼狀況嗎？",
    )


def build_answer(
    question: str,
    classification: Classification,
    search: SearchResult,
    context: str = "",
) -> tuple[str, bool]:
    if needs_disambiguation(question, search):
        return ambiguity_response(classification.category), True

    top = search.results[0]
    steps = answer_steps(top.answer)
    numbered = "\n".join(f"{index}. {step}" for index, step in enumerate(steps, start=1))
    answer = (
        f"看起來是「{top.title}」的情況。你可以先試試：\n\n{numbered}\n\n"
        f"{diagnostic_follow_up(top, classification, question, context)}"
    )
    return answer, True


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

    answer, should_follow_up = build_answer(question, classification, search, context)
    return ChatResponse(
        classification=classification,
        search=search,
        answer=answer,
        needs_follow_up=should_follow_up,
        conversation_context=build_context(context, question) if should_follow_up else None,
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
