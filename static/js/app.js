const STORAGE_KEYS = {
  accessKey: "meitu_access_key",
  secretKey: "meitu_secret_key",
  tasks: "meitu_recent_tasks",
};

const TERMINAL_STATUSES = new Set([2, 10]);
const STATUS_LABELS = {
  "-1": "已过期",
  0: "已创建",
  1: "处理中",
  2: "失败",
  9: "已受理",
  10: "成功",
};

const state = {
  capability: "video_super_resolution",
  source: "url",
  tasks: readTasks(),
  pollTimer: null,
};

const elements = {
  accessKey: document.querySelector("#access-key"),
  secretKey: document.querySelector("#secret-key"),
  videoUrl: document.querySelector("#video-url"),
  submit: document.querySelector("#submit-task"),
  message: document.querySelector("#form-message"),
  history: document.querySelector("#task-history"),
  emptyHistory: document.querySelector("#empty-history"),
  activeTask: document.querySelector("#active-task"),
};

elements.accessKey.value = localStorage.getItem(STORAGE_KEYS.accessKey) || "";
elements.secretKey.value = localStorage.getItem(STORAGE_KEYS.secretKey) || "";

document.querySelectorAll(".capability").forEach((button) => {
  button.addEventListener("click", () => selectCapability(button.dataset.capability));
});

document.querySelectorAll("[data-source]").forEach((button) => {
  button.addEventListener("click", () => selectSource(button.dataset.source));
});

document.querySelector("#toggle-secret").addEventListener("click", () => {
  elements.secretKey.type = elements.secretKey.type === "password" ? "text" : "password";
});

document.querySelector("#clear-credentials").addEventListener("click", () => {
  localStorage.removeItem(STORAGE_KEYS.accessKey);
  localStorage.removeItem(STORAGE_KEYS.secretKey);
  elements.accessKey.value = "";
  elements.secretKey.value = "";
  showMessage("已清除当前站点保存的凭证。", false);
});

document.querySelector("#clear-history").addEventListener("click", () => {
  state.tasks = [];
  saveTasks();
  renderHistory();
});

bindRange("#assign-degree", "#assign-value");
bindRange("#sharp-degree", "#sharp-value");
bindRange("#pro-assign-degree", "#pro-assign-value");
elements.submit.addEventListener("click", submitTask);
renderHistory();

function bindRange(inputSelector, outputSelector) {
  const input = document.querySelector(inputSelector);
  const output = document.querySelector(outputSelector);
  input.addEventListener("input", () => { output.textContent = input.value; });
}

function selectCapability(capability) {
  state.capability = capability;
  document.querySelectorAll(".capability").forEach((button) => {
    button.classList.toggle("active", button.dataset.capability === capability);
  });
  const selected = document.querySelector(`[data-capability="${capability}"] strong`);
  document.querySelector("#capability-title").textContent = selected.textContent.replace(" · ", " ");
  const isPro = capability === "portrait_enhancement_pro";
  document.querySelector("#basic-parameters").classList.toggle("hidden", isPro);
  document.querySelector("#pro-parameters").classList.toggle("hidden", !isPro);
}

function selectSource(source) {
  state.source = source;
  document.querySelectorAll("[data-source]").forEach((button) => {
    const selected = button.dataset.source === source;
    button.classList.toggle("active", selected);
    button.setAttribute("aria-selected", String(selected));
  });
  document.querySelector("#url-source").classList.toggle("hidden", source !== "url");
  document.querySelector("#file-source").classList.toggle("hidden", source !== "file");
  elements.submit.disabled = source === "file";
}

async function submitTask() {
  hideMessage();
  const ak = elements.accessKey.value.trim();
  const sk = elements.secretKey.value.trim();
  const videoUrl = elements.videoUrl.value.trim();
  if (!ak || !sk || !videoUrl) {
    showMessage("请填写 Access Key、Secret Key 和公网视频地址。", true);
    return;
  }
  localStorage.setItem(STORAGE_KEYS.accessKey, ak);
  localStorage.setItem(STORAGE_KEYS.secretKey, sk);
  elements.submit.disabled = true;
  elements.submit.firstElementChild.textContent = "正在提交";
  try {
    const response = await apiRequest("/api/submit", {
      ak,
      sk,
      capability: state.capability,
      video_url: videoUrl,
      params: currentParams(),
    });
    const taskId = response.data?.task_id || response.data?.result?.id;
    if (!taskId) throw new Error("提交成功，但响应中没有 Task ID");
    const task = {
      id: taskId,
      capability: state.capability,
      input: videoUrl,
      submittedAt: new Date().toISOString(),
      checkedAt: new Date().toISOString(),
      status: response.data?.status ?? 9,
      resultUrl: "",
      message: "",
    };
    upsertTask(task);
    showActiveTask(task);
    schedulePoll(task.id, 5000);
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    elements.submit.disabled = state.source === "file";
    elements.submit.firstElementChild.textContent = "提交任务";
  }
}

function currentParams() {
  if (state.capability === "portrait_enhancement_pro") {
    return {
      version: document.querySelector("#pro-version").value,
      assign_degree: Number(document.querySelector("#pro-assign-degree").value),
      sr_mode: Number(document.querySelector("#sr-mode").value),
    };
  }
  return {
    assign_degree: Number(document.querySelector("#assign-degree").value),
    sharp_degree: Number(document.querySelector("#sharp-degree").value),
    sr_rate: Number(document.querySelector("#sr-rate").value),
  };
}

function schedulePoll(taskId, delay) {
  window.clearTimeout(state.pollTimer);
  state.pollTimer = window.setTimeout(() => pollTask(taskId, delay), delay);
}

async function pollTask(taskId, previousDelay) {
  const task = state.tasks.find((item) => item.id === taskId);
  if (!task) return;
  if (Date.now() - Date.parse(task.submittedAt) >= 24 * 60 * 60 * 1000) {
    task.status = -1;
    task.message = "任务查询已超过 24 小时有效期";
    upsertTask(task);
    showActiveTask(task);
    return;
  }
  try {
    const response = await apiRequest("/api/status", {
      ak: elements.accessKey.value.trim(),
      sk: elements.secretKey.value.trim(),
      task_id: taskId,
    });
    const data = response.data || {};
    task.status = data.status;
    task.checkedAt = new Date().toISOString();
    task.message = data.msg || "";
    task.resultUrl = data.result?.urls?.[0] || task.resultUrl;
    upsertTask(task);
    showActiveTask(task);
    if (!TERMINAL_STATUSES.has(Number(task.status)) && Number(task.status) !== -1) {
      schedulePoll(taskId, 5000);
    }
  } catch (error) {
    task.message = error.message;
    upsertTask(task);
    showActiveTask(task);
    schedulePoll(taskId, Math.min(previousDelay * 2, 60000));
  }
}

async function apiRequest(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `请求失败（HTTP ${response.status}）`);
  return data;
}

function showActiveTask(task) {
  const label = STATUS_LABELS[task.status] || `未知状态 ${task.status}`;
  elements.activeTask.classList.remove("hidden");
  elements.activeTask.innerHTML = "";
  const title = document.createElement("strong");
  title.textContent = `${label} · ${task.id}`;
  const detail = document.createElement("p");
  detail.textContent = task.message || task.input;
  elements.activeTask.append(title, detail);
  if (task.resultUrl) {
    const link = document.createElement("a");
    link.href = task.resultUrl;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "打开处理结果";
    elements.activeTask.append(link);
  }
}

function upsertTask(task) {
  state.tasks = [task, ...state.tasks.filter((item) => item.id !== task.id)].slice(0, 30);
  saveTasks();
  renderHistory();
}

function renderHistory() {
  elements.history.innerHTML = "";
  elements.emptyHistory.classList.toggle("hidden", state.tasks.length > 0);
  state.tasks.forEach((task) => {
    const item = document.createElement("article");
    item.className = "task-item";
    const content = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = task.id;
    const subtitle = document.createElement("small");
    subtitle.textContent = `${task.input} · ${new Date(task.submittedAt).toLocaleString("zh-CN")}`;
    content.append(title, subtitle);
    const status = document.createElement("span");
    status.className = `task-status ${Number(task.status) === 10 ? "success" : Number(task.status) === 2 ? "failed" : ""}`;
    status.textContent = STATUS_LABELS[task.status] || `状态 ${task.status}`;
    item.append(content, status);
    elements.history.append(item);
  });
}

function readTasks() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEYS.tasks) || "[]");
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveTasks() {
  localStorage.setItem(STORAGE_KEYS.tasks, JSON.stringify(state.tasks));
}

function showMessage(message, isError) {
  elements.message.textContent = message;
  elements.message.style.borderColor = isError ? "var(--coral)" : "#37a85b";
  elements.message.classList.remove("hidden");
}

function hideMessage() {
  elements.message.classList.add("hidden");
}