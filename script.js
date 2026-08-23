// 內建 FAQ：學生可以直接在這個陣列新增問題類型、關鍵字和答案。
const faqData = [
  {
    category: "設備故障",
    title: "印表機紅燈",
    keywords: ["印表機", "列印", "紅燈", "卡紙", "墨水"],
    answer: "印表機閃紅燈通常是卡紙、墨水不足，或上蓋沒有關緊。請先關閉印表機電源，檢查並取出卡住的紙張，再確認墨水存量與上蓋是否已關好，最後重新開機測試。"
  },
  {
    category: "帳號問題",
    title: "無法登入",
    keywords: ["登入", "帳號", "密碼", "忘記密碼", "登不進去"],
    answer: "請先確認帳號與密碼是否輸入正確，並檢查大小寫輸入。若仍無法登入，請使用「忘記密碼」功能重新設定密碼後再試一次。"
  },
  {
    category: "設備故障",
    title: "設備無法開機",
    keywords: ["開機", "電源", "插座", "沒反應", "無法啟動"],
    answer: "請確認電源線已牢固連接設備與插座，也可以改用其他插座測試。若設備仍完全沒有反應，建議聯絡維修人員進一步檢查。"
  },
  {
    category: "連線問題",
    title: "網路無法連線",
    keywords: ["網路", "wifi", "wi-fi", "連線", "上網", "斷線"],
    answer: "請確認 Wi-Fi 已開啟並選擇正確的網路，接著關閉再重新開啟 Wi-Fi。若仍無法連線，可重新啟動分享器與您的設備後再試一次。"
  },
  {
    category: "操作問題",
    title: "一般操作協助",
    keywords: ["怎麼", "如何", "操作", "設定", "使用"],
    answer: "我了解您遇到操作上的問題。建議先重新開啟目前使用的頁面或程式，並確認操作步驟是否完整。若方便，請補充設備名稱與畫面上的提示訊息，我們就能提供更精確的協助。"
  }
];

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

async function updateSystemStatus() {
  const statusElement = document.querySelector("#systemStatus");
  const label = statusElement.querySelector(".status-label");
  try {
    const response = await fetch("/api/status");
    if (!response.ok) throw new Error("status unavailable");
    const data = await response.json();
    label.textContent = data.mode === "ai" ? "AI Agent Online" : "Demo Mode";
    statusElement.title = data.mode === "ai" ? "目前使用 OpenAI API" : "目前使用本地 FAQ，不會呼叫 OpenAI API";
    statusElement.classList.toggle("is-demo", data.mode !== "ai");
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

function findBestFaq(question) {
  const normalized = question.toLowerCase();
  let bestMatch = faqData[faqData.length - 1];
  let highestScore = 0;

  faqData.forEach((faq) => {
    const score = faq.keywords.reduce((total, keyword) => total + (normalized.includes(keyword.toLowerCase()) ? 1 : 0), 0);
    if (score > highestScore) {
      highestScore = score;
      bestMatch = faq;
    }
  });

  if (highestScore === 0) {
    return {
      category: "其他問題",
      title: "尚無完全相符的 FAQ",
      answer: "目前的 FAQ 知識庫沒有找到完全相符的內容。建議您補充設備或服務名稱、發生時間，以及畫面上出現的錯誤訊息，客服人員就能更快協助您。"
    };
  }
  return bestMatch;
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

async function runAgent(index, workingText, completedText, detail) {
  const card = agentCards[index];
  card.classList.add("is-active");
  card.querySelector(".agent-status").textContent = workingText;
  summaryTitle.textContent = workingText;
  summaryText.textContent = detail;
  await wait(850);
  card.classList.remove("is-active");
  card.classList.add("is-done");
  card.querySelector(".agent-status").textContent = `${completedText} ✓`;
  progressCount.textContent = `${index + 1} / 3`;
  if (flowArrows[index]) flowArrows[index].classList.add("is-passed");
  await wait(280);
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
      body: JSON.stringify({ question })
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
    finishAgent(2, "已產生解決方案");

    typingMessage.querySelector(".message-bubble").textContent = data.answer;
    summaryTitle.textContent = "協作完成";
    summaryText.textContent = `問題分類：${data.classification.category} · 參考資料：${data.search.title}`;
    document.querySelector("#systemStatus .status-label").textContent = data.mode === "ai" ? "AI Agent Online" : "Demo Mode";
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
  resetAgents();
  questionInput.focus();
});
