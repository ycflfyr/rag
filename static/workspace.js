"use strict";

const $ = (id) => document.getElementById(id);
const icons = {
  layers: '<path d="m12 2 10 5-10 5L2 7l10-5Zm-10 10 10 5 10-5M2 17l10 5 10-5"/>',
  chat: '<path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l1.4-4.1a8.5 8.5 0 1 1 15.6-4.4Z"/><path d="M8 11h8m-8 4h5"/>',
  files: '<path d="M5 7V3h9l5 5v13H5V7Zm8-4v6h6M8 13h8m-8 4h6"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
  activity: '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18m-12 5h6"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  up: '<path d="M12 19V5m-6 6 6-6 6 6"/>',
  refresh: '<path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.8 8a7 7 0 0 1 11.5-2L20 9m-16 6 2.7 3A7 7 0 0 0 18.2 16"/>',
  upload: '<path d="M12 16V3m-5 5 5-5 5 5M4 16v4h16v-4"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 10v6m4-6v6"/>',
};

function drawIcon(node) {
  node.setAttribute("aria-hidden", "true");
  node.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' +
    icons[node.dataset.icon] + '</svg>';
}

function icon(name) {
  const node = document.createElement("span");
  node.dataset.icon = name;
  drawIcon(node);
  return node;
}

function element(tag, className, value) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (value !== undefined) node.textContent = value;
  return node;
}

const pages = { chat: "知识问答", library: "知识库", retrieval: "检索测试", system: "运行状态" };
const modelErrors = {
  authentication: "认证失败", rate_limit: "请求受限", timeout: "调用超时",
  upstream_error: "上游服务异常", network: "模型连接中断", invalid_request: "模型请求无效",
  invalid_response: "模型响应格式异常", incomplete_response: "模型响应不完整",
  invalid_citation: "模型引用校验失败", configuration: "模型配置无效",
};

function errorLabel(code) {
  return Object.hasOwn(modelErrors, code) ? modelErrors[code] : "模型调用失败";
}
let currentPage;
let asking = false;
let writing = false;
let pendingIndex = false;

function showPage() {
  const requested = location.hash.slice(1);
  const page = Object.hasOwn(pages, requested) ? requested : "chat";
  if (page === currentPage) return;
  currentPage = page;
  for (const key of Object.keys(pages)) $(key).hidden = key !== page;
  for (const link of document.querySelectorAll("[data-page]")) {
    if (link.dataset.page === page) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  $("page-title").textContent = pages[page];
  $("new-chat").hidden = page !== "chat" || !$("messages").childElementCount;
  window.scrollTo(0, 0);
  if (page === "library") refreshDocuments();
  if (page === "system") refreshHealth();
}

function feedback(id, message = "", tone = "") {
  const node = $(id);
  node.textContent = message;
  node.dataset.tone = tone;
  node.hidden = !message;
}

function apiError(data, status) {
  if (typeof data?.detail === "string") return new Error(data.detail);
  if (status === 422) return new Error("请检查输入内容和参数。");
  return new Error("请求失败（HTTP " + status + "）。");
}

async function request(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("无法连接服务，请检查连接后重试。");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) throw apiError(data, response.status);
  return data;
}

function askApi(question, topK) {
  return request("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, top_k: topK }),
  });
}

function sourceCard(item, index) {
  const card = element("details", "source-card");
  const summary = element("summary");
  summary.append(icon("files"), element("span", "file-name", item.source));
  if (index !== undefined) {
    summary.append(element("span", "source-meta", "#" + (item.rank ?? index + 1) + " · " + item.score));
    if (item.accepted === false) summary.append(element("span", "source-meta", "低于阈值"));
  }
  summary.append(icon("chevron"));
  const metadata = item.metadata || {};
  const labels = [item.path && item.path !== item.source ? item.path : ""];
  if (metadata.page_start != null) {
    const end = metadata.page_end;
    labels.push(end && end !== metadata.page_start ?
      "第 " + metadata.page_start + "–" + end + " 页" : "第 " + metadata.page_start + " 页");
  }
  if (metadata.chunk_index != null) labels.push("片段 " + (metadata.chunk_index + 1));
  const body = element("div", "source-body");
  body.append(element("p", "source-meta", ["原文片段", ...labels.filter(Boolean)].join(" · ")),
    element("p", "excerpt", item.excerpt || "此片段没有可显示的原文。"));
  card.append(summary, body);
  return card;
}

function evidenceBlock(title, entries, ranked = false) {
  const block = element("section", "evidence");
  block.append(element("h3", "", title + "（" + entries.length + "）"));
  entries.forEach((entry, index) => block.append(sourceCard(entry, ranked ? index : undefined)));
  return block;
}

function scrollToReply(reply) {
  if (currentPage === "chat") reply.scrollIntoView({ block: "nearest" });
}

async function send(question, existingReply) {
  if (!question || asking) return;
  const form = $("ask-form");
  const button = form.querySelector("button[type=submit]");
  asking = true;
  button.disabled = $("new-chat").disabled = true;
  let reply = existingReply;
  if (!reply) {
    $("welcome").hidden = true;
    $("new-chat").hidden = false;
    const bubble = element("div", "question-bubble", question);
    bubble.setAttribute("aria-label", "你的问题");
    reply = element("article", "reply");
    const mark = icon("layers");
    mark.className = "assistant-mark";
    reply.append(mark, element("div", "reply-body"));
    $("messages").append(bubble, reply);
  }
  const body = reply.lastElementChild;
  const title = element("h2", "reply-title", "知识助手");
  const status = element("span", "reply-status", "正在检索并准备回答…");
  status.setAttribute("role", "status");
  const content = element("div");
  title.append(status);
  body.replaceChildren(title, content);
  scrollToReply(reply);
  try {
    const data = await askApi(question);
    const mode = { llm: "模型回答", extractive: "原文摘录", fallback: "模型暂不可用 · 原文摘录", refusal: "证据不足" };
    status.textContent = mode[data.generation_mode] || "";
    if (data.answer_status === "model_not_configured") status.textContent = "模型未配置 · 原文摘录";
    if (data.model_error) status.textContent = errorLabel(data.model_error) + " · 原文摘录";
    content.append(element("p", "answer-text", data.answer));
    const citations = data.citations || [];
    const cited = new Set(citations.map((entry) => entry.citation_id));
    const related = (data.sources || []).filter((entry) => !cited.has(entry.chunk_uid));
    if (citations.length) content.append(evidenceBlock("引用来源", citations));
    if (related.length) content.append(evidenceBlock("其他召回片段", related, true));
  } catch (error) {
    status.textContent = "回答失败";
    status.dataset.tone = "error";
    const retry = element("button", "button secondary", "重试");
    retry.prepend(icon("refresh"));
    retry.addEventListener("click", () => send(question, reply));
    content.className = "reply-body";
    content.append(element("p", "answer-text", error.message), retry);
  } finally {
    asking = false;
    button.disabled = $("new-chat").disabled = false;
  }
}

$("ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("question");
  if (asking || !input.value.trim()) return;
  const question = input.value.trim();
  input.value = "";
  send(question);
});

$("question").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault();
    $("ask-form").requestSubmit();
  }
});

for (const suggestion of document.querySelectorAll("[data-question]")) {
  suggestion.addEventListener("click", () => {
    $("question").value = suggestion.dataset.question;
    $("question").focus();
  });
}

$("new-chat").addEventListener("click", () => {
  $("messages").replaceChildren();
  $("welcome").hidden = false;
  $("new-chat").hidden = true;
  $("question").value = "";
  $("question").focus();
  window.scrollTo(0, 0);
});

function fileSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 ** 2) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / 1024 ** 2).toFixed(1) + " MB";
}

let nextDocumentRequest = 0;
async function refreshDocuments() {
  const sequence = ++nextDocumentRequest;
  $("retry-docs").hidden = true;
  $("document-status").textContent = "正在加载文档…";
  try {
    const { documents } = await request("/api/documents");
    if (sequence !== nextDocumentRequest) return;
    const rows = documents.map((file) => {
      const row = element("tr");
      const name = element("td");
      name.append(icon("files"), document.createTextNode(file.name));
      row.append(name, element("td", "", file.type.toUpperCase()), element("td", "", fileSize(file.size)));
      return row;
    });
    $("documents").replaceChildren(...rows);
    $("document-count").textContent = documents.length + " 份";
    $("document-status").textContent = documents.length ? "" : "暂时没有文档。";
  } catch (error) {
    if (sequence !== nextDocumentRequest) return;
    $("documents").replaceChildren();
    $("document-count").textContent = "";
    $("document-status").textContent = error.message;
    $("retry-docs").hidden = false;
  }
}

function setWriting(active) {
  writing = active;
  $("rebuild").disabled = $("file").disabled = $("upload-form").querySelector("button").disabled = active;
}

function uploadFile(file) {
  const progress = $("upload-progress");
  const body = new FormData();
  body.append("file", file);
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/documents/import");
    xhr.responseType = "json";
    xhr.upload.addEventListener("progress", ({ lengthComputable, loaded, total }) => {
      if (lengthComputable && total > 0) progress.value = loaded / total * 100;
    });
    xhr.addEventListener("load", () => {
      if (xhr.status >= 200 && xhr.status < 300 && xhr.response) resolve(xhr.response);
      else reject(apiError(xhr.response, xhr.status));
    });
    xhr.addEventListener("error", () => reject(new Error("上传连接中断，请重试。")));
    xhr.send(body);
  });
}

$("upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = $("file");
  const file = input.files[0];
  if (writing || !file) return;
  const progress = $("upload-progress");
  progress.removeAttribute("value");
  progress.hidden = false;
  feedback("library-feedback", "正在上传 " + file.name + "…");
  setWriting(true);
  try {
    const data = await uploadFile(file);
    input.value = "";
    pendingIndex = true;
    feedback("library-feedback", data.file + " 已导入。重建索引后即可参与问答。", "warning");
    await refreshDocuments();
  } catch (error) {
    const suffix = pendingIndex ? " 之前导入的文档仍需重建索引。" : "";
    feedback("library-feedback", error.message + suffix, "error");
  } finally {
    progress.hidden = true;
    setWriting(false);
  }
});

$("rebuild").addEventListener("click", async () => {
  if (writing) return;
  setWriting(true);
  feedback("library-feedback", "正在重建索引…");
  try {
    const data = await request("/api/knowledge/rebuild", { method: "POST" });
    pendingIndex = false;
    feedback("library-feedback", "索引已更新，共 " + data.documents + " 份文档、" + data.chunks + " 个片段。", "success");
    await refreshHealth();
  } catch (error) {
    feedback("library-feedback", error.message, "error");
  } finally {
    setWriting(false);
  }
});

$("retrieval-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = $("retrieval-question").value.trim();
  const button = event.currentTarget.querySelector("button");
  if (!question || button.disabled) return;
  button.disabled = true;
  $("result-count").textContent = "";
  $("retrieval-results").replaceChildren();
  feedback("retrieval-feedback", "正在请求召回结果…");
  try {
    const threshold = $("min-score").value;
    const data = await request("/api/retrieval", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, top_k: Number($("top-k").value), min_score: threshold === "" ? null : Number(threshold) }),
    });
    const { sources } = data;
    $("result-count").textContent = sources.filter((item) => item.accepted).length + " / " + sources.length + " 个达标 · " + data.elapsed_ms + " ms";
    $("retrieval-results").replaceChildren(...sources.map((item, index) => sourceCard(item, index)));
    feedback("retrieval-feedback", sources.length ? "" : "没有召回符合当前条件的片段。", "warning");
  } catch (error) {
    feedback("retrieval-feedback", error.message, "error");
  } finally {
    button.disabled = false;
  }
});

async function refreshHealth() {
  const button = $("refresh-health");
  if (button.disabled) return;
  button.disabled = true;
  $("health-label").textContent = "正在检查服务";
  $("health-dot").dataset.tone = "";
  feedback("system-feedback", "正在获取状态…");
  const status = $("system-health");
  try {
    const data = await request("/api/health");
    if (data.status !== "ok") throw new Error("服务当前未就绪。");
    $("health-label").textContent = status.textContent = "运行正常";
    $("health-dot").dataset.tone = status.dataset.tone = "success";
    $("indexed-documents").textContent = data.knowledge_base.documents;
    $("indexed-chunks").textContent = data.knowledge_base.chunks;
    renderProvider(data.provider);
    feedback("system-feedback");
  } catch (error) {
    $("health-label").textContent = status.textContent = "无法获取状态";
    $("health-dot").dataset.tone = status.dataset.tone = "error";
    $("indexed-documents").textContent = $("indexed-chunks").textContent = "—";
    renderProvider();
    feedback("system-feedback", error.message, "error");
  } finally {
    button.disabled = false;
  }
}

function renderProvider(provider) {
  const states = {
    not_configured: "未配置 · 使用原文摘录", disabled: "已停用 · 使用原文摘录",
    unverified: "已配置 · 等待首次调用", available: "最近调用成功", degraded: "最近调用失败",
  };
  $("model-state").textContent = states[provider?.state] || "—";
  $("model-name").textContent = provider?.model || "—";
  const call = provider?.last_call;
  const tokenCount = call?.usage?.total_tokens;
  $("model-call").textContent = call ? [
    new Date(call.at).toLocaleString(),
    call.elapsed_ms != null ? call.elapsed_ms + " ms" : null,
    tokenCount != null ? tokenCount + " Token" : null,
  ].filter(Boolean).join(" · ") : "—";
  const error = provider?.last_error;
  $("model-error").textContent = error ?
    errorLabel(error.error_type) + " · " + new Date(error.at).toLocaleString() : "—";
}

document.querySelectorAll("[data-icon]").forEach(drawIcon);
$("retry-docs").addEventListener("click", refreshDocuments);
$("refresh-health").addEventListener("click", refreshHealth);
window.addEventListener("hashchange", showPage);
showPage();
refreshHealth();
