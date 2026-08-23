const chatForm = document.querySelector("#chatForm");
const questionInput = document.querySelector("#questionInput");
const sendButton = document.querySelector("#sendButton");
const chatMessages = document.querySelector("#chatMessages");
const clearButton = document.querySelector("#clearButton");
const progressCount = document.querySelector("#progressCount");
const summaryTitle = document.querySelector("#summaryTitle");
const summaryText = document.querySelector("#summaryText");
const agentCards = [...document.querySelectorAll(".agent-card")];
const flowArrows = [...document.querySelectorAll(".flow-arrow")];
const themeToggle = document.querySelector("#themeToggle");
let isProcessing = false;
let conversationContext = null;

async function updateSystemStatus() {
  const statusElement = document.querySelector("#systemStatus");
  const label = statusElement.querySelector(".status-label");
  try {
    const response = await fetch("/api/status");
    if (!response.ok) throw new Error("status unavailable");
    const data = await response.json();
    label.textContent = "Demo Mode";
    statusElement.title = `目前使用 ${data.faq_count || 0} 筆本地 FAQ，不會呼叫付費 API`;
    statusElement.classList.add("is-demo");
    if (data.faq_count) document.querySelector("#faqMetric").textContent = `${data.faq_count} 筆 FAQ`;
  } catch {
    label.textContent = "服務未連線";
    statusElement.title = "請透過 FastAPI 啟動網站";
    statusElement.classList.add("is-offline");
  }
}

updateSystemStatus();

// 優先使用曾經選擇的主題；第一次開啟則參考作業系統設定。
function getInitialTheme() {
  const savedTheme = localStorage.getItem("ai-service-theme");
  if (savedTheme === "light" || savedTheme === "dark") return savedTheme;
  return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

function applyTheme(theme) {
  const isDark = theme === "dark";
  document.documentElement.dataset.theme = theme;
  themeToggle.querySelector(".theme-icon").textContent = isDark ? "☀️" : "🌙";
  themeToggle.querySelector(".theme-label").textContent = isDark ? "淺色模式" : "深色模式";
  themeToggle.setAttribute("aria-label", isDark ? "切換為淺色模式" : "切換為深色模式");
  themeToggle.setAttribute("aria-pressed", String(isDark));
}

applyTheme(getInitialTheme());

themeToggle.addEventListener("click", () => {
  const nextTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(nextTheme);
  localStorage.setItem("ai-service-theme", nextTheme);
});

function wait(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

function getCurrentTime() {
  return new Intl.DateTimeFormat("zh-TW", { hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date());
}

function escapeHtml(text) {
  const element = document.createElement("div");
  element.textContent = text;
  return element.innerHTML;
}

function addMessage(text, sender, typing = false) {
  const article = document.createElement("article");
  article.className = `message ${sender === "user" ? "user-message" : "ai-message"}`;
  const safeText = escapeHtml(text);
  article.innerHTML = `
    <div class="avatar ${sender === "user" ? "user-avatar" : "ai-avatar"}" aria-hidden="true">${sender === "user" ? "YOU" : "AI"}</div>
    <div>
      <div class="message-meta">${sender === "user" ? "您" : "AI 客服小幫手"} <time>${getCurrentTime()}</time></div>
      <div class="message-bubble">${typing ? '<span class="typing" aria-label="正在輸入"><span></span><span></span><span></span></span>' : safeText}</div>
    </div>`;
  chatMessages.appendChild(article);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  return article;
}

function resetAgents() {
  agentCards.forEach((card) => {
    card.classList.remove("is-active", "is-done");
    card.querySelector(".agent-status").textContent = "等待任務";
  });
  flowArrows.forEach((arrow) => arrow.classList.remove("is-passed"));
  progressCount.textContent = "0 / 3";
  summaryTitle.textContent = "準備就緒";
  summaryText.textContent = "輸入問題後，三位 Agent 將依序合作。";
}

function startAgent(index, workingText, detail) {
  const card = agentCards[index];
  card.classList.remove("is-done");
  card.classList.add("is-active");
  card.querySelector(".agent-status").textContent = workingText;
  summaryTitle.textContent = workingText;
  summaryText.textContent = detail;
}

function finishAgent(index, detail) {
  const card = agentCards[index];
  card.classList.remove("is-active");
  card.classList.add("is-done");
  card.querySelector(".agent-status").textContent = `完成 ✓ · ${detail}`;
  progressCount.textContent = `${index + 1} / 3`;
  if (flowArrows[index]) flowArrows[index].classList.add("is-passed");
}

async function processQuestion(question) {
  isProcessing = true;
  sendButton.disabled = true;
  questionInput.disabled = true;
  resetAgents();
  addMessage(question, "user");
  const typingMessage = addMessage("", "ai", true);
  startAgent(0, "分析中...", "分類 Agent 正在理解您的問題。");

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, context: conversationContext })
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "AI 服務目前暫時無法使用，請稍後再試。");

    finishAgent(0, data.classification.category);
    await wait(280);
    startAgent(1, "搜尋中...", "搜尋 Agent 正在比對本地 FAQ 知識庫。");
    await wait(520);
    const searchDetail = data.search.matched_count > 0 ? `找到 ${data.search.matched_count} 筆相關資料` : "沒有相符資料";
    finishAgent(1, searchDetail);
    await wait(280);
    startAgent(2, "生成回答中...", "回答 Agent 正在根據分類與 FAQ 整理解決方案。");
    await wait(520);
    const answerStatus = data.diagnosis_complete
      ? "已完成初步診斷"
      : data.needs_follow_up
        ? (conversationContext ? "已產生下一個診斷步驟" : "已產生診斷追問")
        : "已產生處理建議";
    finishAgent(2, answerStatus);

    typingMessage.querySelector(".message-bubble").textContent = data.answer;
    conversationContext = data.needs_follow_up ? data.conversation_context : null;
    summaryTitle.textContent = data.needs_follow_up ? "等待補充資訊" : "協作完成";
    summaryText.textContent = `問題分類：${data.classification.category} · 參考資料：${data.search.title}`;
    document.querySelector("#systemStatus .status-label").textContent = "Demo Mode";
  } catch (error) {
    typingMessage.querySelector(".message-bubble").textContent = error.message || "AI 服務目前暫時無法使用，請稍後再試。";
    resetAgents();
    summaryTitle.textContent = "暫時無法處理";
    summaryText.textContent = "請稍後再試，或確認網站後端是否正常運作。";
  } finally {
    chatMessages.scrollTop = chatMessages.scrollHeight;
    isProcessing = false;
    sendButton.disabled = false;
    questionInput.disabled = false;
    questionInput.focus();
  }
}

chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question || isProcessing) return;
  questionInput.value = "";
  questionInput.style.height = "auto";
  processQuestion(question);
});

questionInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    chatForm.requestSubmit();
  }
});

questionInput.addEventListener("input", () => {
  questionInput.style.height = "auto";
  questionInput.style.height = `${Math.min(questionInput.scrollHeight, 100)}px`;
});

document.querySelectorAll("[data-question]").forEach((button) => {
  button.addEventListener("click", () => {
    if (isProcessing) return;
    questionInput.value = button.dataset.question;
    questionInput.focus();
  });
});

clearButton.addEventListener("click", () => {
  if (isProcessing) return;
  chatMessages.innerHTML = "";
  addMessage("👋 您好，我是 AI Service Team。聊天紀錄已清除，請告訴我您遇到的問題。", "ai");
  conversationContext = null;
  resetAgents();
  questionInput.focus();
});
