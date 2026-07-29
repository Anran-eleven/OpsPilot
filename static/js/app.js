import {
  analyzeCsv,
  deleteRemoteHistory,
  generateInsight,
  generateReport,
  getJson,
  listRemoteHistory,
  previewCsv,
  renameRemoteHistory,
  saveRemoteHistory,
} from "./api.js";
import { renderCharts, resizeCharts } from "./charts.js";
import { deleteRecord, readStore, renameRecord, saveRecord } from "./history-store.js";
import { resetAnalysisInput, state } from "./state.js";

const FIELDS = [
  ["date", "日期", true],
  ["orderId", "订单编号", true],
  ["amount", "支付金额", true],
  ["userId", "用户编号", false],
  ["channel", "渠道", false],
  ["product", "商品", false],
  ["status", "订单状态", false],
  ["visitCount", "访问数", false],
  ["cartCount", "加购数", false],
  ["checkoutCount", "结算数", false],
  ["payCount", "支付数", false],
];

const fileInput = document.getElementById("file-input");
const dialog = document.getElementById("upload-dialog");
const statusRegion = document.getElementById("status-region");
const errorRegion = document.getElementById("error-region");
const filterForm = document.getElementById("filter-form");
const settingsForm = document.getElementById("project-settings-form");

function setStatus(kind, title, detail) {
  statusRegion.dataset.state = kind;
  statusRegion.querySelector("h2").textContent = title;
  statusRegion.querySelector("p").textContent = detail;
}

function showError(error, focus = true) {
  errorRegion.textContent = error.message || "操作失败，请稍后重试";
  errorRegion.hidden = false;
  setStatus("error", "本次操作未完成", errorRegion.textContent);
  if (focus) errorRegion.focus();
}

function clearError() {
  errorRegion.hidden = true;
  errorRegion.textContent = "";
}

function setBusy(busy, title = "正在处理数据") {
  document.querySelectorAll("button").forEach((button) => {
    if (!button.closest("nav")) button.disabled = busy;
  });
  if (busy) setStatus("loading", title, "CSV 仅在本次请求的服务器内存中处理，请稍候。 ");
}

function createCell(tag, value) {
  const cell = document.createElement(tag);
  cell.textContent = value ?? "";
  return cell;
}

function renderPreview(preview) {
  const file = preview.file;
  document.getElementById("file-summary").textContent = `${file.name} · ${file.rowCount.toLocaleString("zh-CN")} 行 · ${file.columnCount} 列 · ${file.encoding}`;
  const head = document.getElementById("preview-head");
  const body = document.getElementById("preview-body");
  head.replaceChildren();
  body.replaceChildren();
  const headerRow = document.createElement("tr");
  preview.columns.forEach((column) => headerRow.append(createCell("th", column.name)));
  head.append(headerRow);
  preview.previewRows.forEach((row) => {
    const tr = document.createElement("tr");
    preview.columns.forEach((column) => tr.append(createCell("td", row[column.name])));
    body.append(tr);
  });
}

function renderMapping(preview) {
  const grid = document.getElementById("mapping-grid");
  grid.replaceChildren();
  FIELDS.forEach(([field, label, required]) => {
    const wrapper = document.createElement("label");
    wrapper.className = "mapping-field";
    const title = document.createElement("strong");
    title.textContent = `${label}${required ? " *" : ""}`;
    const hint = document.createElement("span");
    hint.textContent = required ? "开始分析所必需" : "可选；缺少时相关模块不可用";
    const select = document.createElement("select");
    select.name = field;
    select.required = required;
    select.append(new Option("未映射", ""));
    preview.columns.forEach((column) => select.append(new Option(`${column.name} · ${column.inferredType}`, column.name)));
    select.value = preview.mappingSuggestions[field]?.sourceColumn || "";
    wrapper.append(title, hint, select);
    grid.append(wrapper);
  });
}

function collectMapping() {
  const mapping = {};
  new FormData(document.getElementById("mapping-form")).forEach((value, key) => {
    if (value && FIELDS.some(([field]) => field === key)) mapping[key] = value;
  });
  const missing = FIELDS.filter(([, , required]) => required).map(([field]) => field).filter((field) => !mapping[field]);
  if (missing.length) throw new Error("请先完成日期、订单编号和支付金额的字段映射");
  const values = Object.values(mapping);
  if (new Set(values).size !== values.length) throw new Error("同一上传列不能映射到多个标准字段");
  return mapping;
}

function showWizardStep(step) {
  state.wizardStep = step;
  document.querySelectorAll("[data-panel]").forEach((panel) => { panel.hidden = Number(panel.dataset.panel) !== step; });
  document.querySelectorAll(".stepper [data-step]").forEach((item) => item.classList.toggle("active", Number(item.dataset.step) === step));
  document.getElementById("wizard-back").hidden = step === 1;
  document.getElementById("wizard-next").hidden = step === 3;
  document.getElementById("analyze-button").hidden = step !== 3;
  if (step === 3) {
    state.mapping = collectMapping();
    const required = ["date", "orderId", "amount"].map((field) => state.mapping[field]).join("、");
    document.getElementById("confirmation-summary").textContent = `将按 ${required} 计算核心指标；有状态字段时仅保留 paid / completed，否则按金额大于 0 判断。原始明细不会保存。`;
  }
}

async function prepareFile(file) {
  if (!file) return;
  clearError();
  resetAnalysisInput(file);
  setBusy(true, "正在生成安全预览");
  try {
    state.preview = await previewCsv(file);
    renderPreview(state.preview);
    renderMapping(state.preview);
    showWizardStep(1);
    dialog.showModal();
    setStatus("success", "预览已生成", "请在向导中确认字段映射和分析口径。 ");
  } catch (error) {
    showError(error);
  } finally {
    setBusy(false);
  }
}

function comparisonText(comparison) {
  if (!comparison?.available) return "暂无可比的上一周期数据";
  const direction = comparison.changeRate >= 0 ? "上升" : "下降";
  return `较上一周期${direction} ${Math.abs(comparison.changeRate).toFixed(1)}%`;
}

function renderMetrics(result) {
  document.querySelectorAll("[data-metric]").forEach((card) => {
    const key = card.dataset.metric;
    const metric = result.metrics[key];
    if (!metric) return;
    card.querySelector("strong").textContent = metric.displayValue;
    const detail = metric.available ? comparisonText(result.comparisons[key]) : metric.unavailableReason;
    card.querySelector("small").textContent = detail || metric.formula;
  });
}

function replaceList(id, items, fallback) {
  const list = document.getElementById(id);
  list.replaceChildren();
  (items.length ? items : [fallback]).forEach((text) => list.append(createCell("li", text)));
}

function currentHistoryRecord() {
  if (!state.analysis || !state.projectId) return null;
  return {
    projectId: state.projectId,
    name: state.projectName || "未命名分析",
    mapping: state.mapping,
    settings: state.settings,
    analysis: state.analysis,
    insight: state.insight,
    report: state.report,
    createdAt: state.createdAt || new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  };
}

function renderInsightResult(result) {
  if (!result?.content) return;
  const content = result.content;
  document.getElementById("insight-source").textContent = result.source === "ai" ? "AI 生成" : "规则模板生成";
  document.getElementById("insight-overview").textContent = content.overview;
  replaceList("insight-highlights", (content.highlights || []).map((item) => `${item.title}：${item.fact}`), "本周期暂无可用亮点");
  replaceList("insight-risks", (content.risks || []).map((item) => `${item.title}：${item.fact}`), "本周期暂无规则风险");
  replaceList("insight-actions", content.actions || [], "继续观察下一周期变化");
}

function renderReportRecord(report) {
  document.getElementById("report-editor").value = report?.markdown || "";
  if (report?.markdown) document.getElementById("report-source").textContent = "已从浏览器历史恢复；可以继续编辑。";
}

function renderHistory() {
  const store = readStore();
  document.getElementById("history-count").textContent = `${store.projects.length} / ${store.maxRecords}`;
  const container = document.getElementById("history-list");
  container.replaceChildren();
  if (!store.projects.length) {
    const empty = document.createElement("p");
    empty.className = "empty-copy";
    empty.textContent = "暂无历史记录";
    container.append(empty);
    return;
  }
  store.projects.forEach((record) => {
    const item = document.createElement("article");
    item.className = "history-item";
    const summary = document.createElement("div");
    const title = createCell("strong", record.name);
    const period = record.analysis?.meta?.period || {};
    const detail = createCell("small", `${period.start || "--"} 至 ${period.end || "--"} · ${new Date(record.updatedAt).toLocaleString("zh-CN")}`);
    summary.append(title, detail);
    const actions = document.createElement("div");
    actions.className = "history-actions";
    const restore = createCell("button", "恢复");
    restore.className = "secondary-button";
    restore.type = "button";
    restore.addEventListener("click", () => {
      state.file = null;
      state.preview = null;
      state.projectId = record.projectId;
      state.projectName = record.name;
      state.mapping = record.mapping || record.analysis?.mapping || {};
      state.settings = record.settings || record.analysis?.settings || {};
      state.insight = record.insight || null;
      state.report = record.report || null;
      renderAnalysis(record.analysis, { persist: false });
      renderInsightResult(state.insight);
      renderReportRecord(state.report);
      setStatus("success", "历史汇总已恢复", "原始 File 未保存；修改口径或筛选时请重新选择 CSV。 ");
      document.querySelector(".metric-grid").scrollIntoView({ behavior: "smooth" });
    });
    const rename = createCell("button", "重命名");
    rename.className = "text-button";
    rename.type = "button";
    rename.addEventListener("click", () => {
      const name = window.prompt("输入新的项目名称", record.name)?.trim();
      if (!name) return;
      renameRecord(record.projectId, name);
      if (state.projectId === record.projectId) state.projectName = name;
      renderHistory();
      if (state.historyBackend === "mysql") renameRemoteHistory(state.clientId, record.projectId, name).catch(() => { document.getElementById("sync-status").textContent = "云端重命名待同步"; });
    });
    const remove = createCell("button", "删除");
    remove.className = "danger-button";
    remove.type = "button";
    remove.addEventListener("click", () => {
      if (!window.confirm("仅删除 OpsPilot 的聚合历史，不会删除你电脑中的原始 CSV。确定删除吗？")) return;
      deleteRecord(record.projectId);
      renderHistory();
      if (state.historyBackend === "mysql") deleteRemoteHistory(state.clientId, record.projectId).catch(() => { document.getElementById("sync-status").textContent = "云端删除待同步"; });
    });
    actions.append(restore, rename, remove);
    item.append(summary, actions);
    container.append(item);
  });
}

function persistCurrentHistory() {
  const record = currentHistoryRecord();
  if (!record) return;
  saveRecord(record);
  renderHistory();
  if (state.historyBackend === "mysql") {
    saveRemoteHistory(state.clientId, record)
      .then(() => { document.getElementById("sync-status").textContent = "本地 + MySQL 已同步"; })
      .catch(() => { document.getElementById("sync-status").textContent = "已保存在本地，MySQL 待同步"; });
  }
}

function renderSummaries(result) {
  const sales = result.metrics.totalSales.displayValue;
  const orders = result.metrics.validOrders.displayValue;
  document.getElementById("trend-summary").textContent = result.trend.length ? `${result.meta.period.start} 至 ${result.meta.period.end}，总销售额 ${sales}，有效订单 ${orders}。` : "当前筛选周期没有有效趋势数据。";
  document.getElementById("channel-summary").textContent = result.channels.length ? `销售额最高渠道为 ${result.channels[0].name}，贡献 ¥${result.channels[0].sales.toLocaleString("zh-CN")}。` : result.modules.channel.unavailableReason || "当前周期没有渠道数据。";
  document.getElementById("product-summary").textContent = result.products.length ? `销售额最高商品为 ${result.products[0].name}，贡献 ¥${result.products[0].sales.toLocaleString("zh-CN")}。` : result.modules.product.unavailableReason || "当前周期没有商品数据。";
  document.getElementById("funnel-summary").textContent = result.funnel.length ? `已汇总 ${result.funnel.length} 个漏斗阶段；转化率 ${result.metrics.conversionRate.displayValue}。` : result.modules.funnel.unavailableReason || "当前周期没有漏斗数据。";
}

function updateFilterOptions(result) {
  if (!state.filterOptions.channels.length) state.filterOptions.channels = result.channels.map((item) => item.name);
  if (!state.filterOptions.products.length) state.filterOptions.products = result.products.map((item) => item.name);
  [["channels", "全部渠道"], ["products", "全部商品"]].forEach(([name, placeholder]) => {
    const select = filterForm.elements[name];
    const previous = select.value;
    select.replaceChildren(new Option(placeholder, ""));
    state.filterOptions[name].forEach((value) => select.append(new Option(value, value)));
    select.value = previous;
  });
}

function renderAnalysis(result, { persist = true } = {}) {
  state.analysis = result;
  renderMetrics(result);
  renderCharts(result);
  renderSummaries(result);
  updateFilterOptions(result);
  filterForm.hidden = false;
  filterForm.elements.dateFrom.value = result.settings?.dateFrom || result.meta.period.start || "";
  filterForm.elements.dateTo.value = result.settings?.dateTo || result.meta.period.end || "";
  document.getElementById("quality-score").textContent = `${result.quality.score} / 100`;
  const stats = result.quality.statistics;
  const qualityItems = [
    `输入 ${stats.inputRows} 行，本周期有效 ${stats.validRows} 行`,
    `无效日期 ${stats.invalidDates} 行，非法金额 ${stats.invalidAmounts} 行`,
    `重复订单 ${stats.duplicateOrders} 行，状态排除 ${stats.excludedByStatus} 行`,
    ...result.quality.warnings.map((warning) => warning.message),
  ];
  replaceList("quality-list", qualityItems, "未发现数据质量提示");
  replaceList("anomaly-list", result.anomalies.map((item) => item.fact || item.message), "当前没有达到阈值的规则异常");
  const labels = { success: "分析完成", partial: "部分模块可用", empty: "当前筛选无有效订单" };
  setStatus(result.status, labels[result.status] || "分析完成", `分析周期：${result.meta.period.start || "--"} 至 ${result.meta.period.end || "--"}。指标均由后端计算。`);
  settingsForm.elements.projectName.value = state.projectName || "";
  settingsForm.elements.validStatuses.value = (state.settings.validStatuses || ["paid", "completed"]).join(", ");
  settingsForm.elements.declineThreshold.value = state.settings.declineThreshold ?? 10;
  settingsForm.elements.aovChangeThreshold.value = state.settings.aovChangeThreshold ?? 30;
  settingsForm.elements.qualityThreshold.value = state.settings.qualityThreshold ?? 80;
  settingsForm.elements.reportType.value = state.settings.reportType || "brief";
  settingsForm.elements.aiMaxRetries.value = String(state.settings.aiMaxRetries ?? 0);
  document.getElementById("report-type").value = state.settings.reportType || "brief";
  if (persist) persistCurrentHistory();
}

async function runAnalysis(settings = state.settings) {
  if (!state.file) {
    showError(new Error("原始文件已不在浏览器中，请重新选择 CSV"));
    return;
  }
  clearError();
  setBusy(true, "正在执行 ETL 与指标计算");
  try {
    state.settings = settings;
    const result = await analyzeCsv(state.file, state.mapping, settings);
    renderAnalysis(result);
    if (dialog.open) dialog.close();
  } catch (error) {
    showError(error);
  } finally {
    setBusy(false);
  }
}

document.querySelectorAll("#upload-button, [data-action='upload']").forEach((button) => button.addEventListener("click", () => fileInput.click()));
fileInput.addEventListener("change", () => { prepareFile(fileInput.files[0]); fileInput.value = ""; });

document.getElementById("demo-button").addEventListener("click", async () => {
  clearError();
  setBusy(true, "正在加载示例数据");
  try {
    const response = await fetch("/static/data/demo.csv");
    if (!response.ok) throw new Error("示例数据暂时无法加载");
    const file = new File([await response.blob()], "demo.csv", { type: "text/csv" });
    await prepareFile(file);
  } catch (error) {
    showError(error);
  } finally {
    setBusy(false);
  }
});

document.getElementById("close-dialog").addEventListener("click", () => dialog.close());
document.getElementById("wizard-back").addEventListener("click", () => showWizardStep(Math.max(1, state.wizardStep - 1)));
document.getElementById("wizard-next").addEventListener("click", () => {
  try { clearError(); showWizardStep(Math.min(3, state.wizardStep + 1)); } catch (error) { showError(error); }
});
document.getElementById("analyze-button").addEventListener("click", () => {
  if (!document.getElementById("confirm-analysis").checked) {
    showError(new Error("请确认字段映射与有效订单口径"));
    return;
  }
  runAnalysis({});
});

filterForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const values = new FormData(filterForm);
  runAnalysis({
    dateFrom: values.get("dateFrom") || null,
    dateTo: values.get("dateTo") || null,
    channels: values.get("channels") ? [values.get("channels")] : [],
    products: values.get("products") ? [values.get("products")] : [],
  });
});
filterForm.addEventListener("reset", () => { window.setTimeout(() => runAnalysis({}), 0); });
window.addEventListener("resize", resizeCharts);

const navigationTargets = {
  overview: document.querySelector(".welcome"),
  analysis: document.querySelector(".metric-grid"),
  insight: document.getElementById("insight-panel"),
  report: document.getElementById("report-panel"),
  history: document.getElementById("history-panel"),
  settings: document.getElementById("settings-panel"),
};

function setActiveNavigation(view) {
  document.querySelectorAll(".nav-item[data-view]").forEach((item) => {
    const active = item.dataset.view === view;
    item.classList.toggle("active", active);
    if (active) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  });
  document.getElementById("mobile-nav").value = view;
}

function navigateTo(view) {
  const target = navigationTargets[view];
  if (!target) return;
  setActiveNavigation(view);
  target.scrollIntoView({ behavior: "smooth", block: "start" });
  if (target.hasAttribute("tabindex")) target.focus({ preventScroll: true });
}

function syncNavigationToScroll() {
  const topbarHeight = document.querySelector(".topbar")?.getBoundingClientRect().height || 0;
  const activationLine = topbarHeight + 28;
  let activeView = "overview";
  Object.entries(navigationTargets).forEach(([view, target]) => {
    if (target && target.getBoundingClientRect().top <= activationLine) activeView = view;
  });
  if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) {
    activeView = Object.keys(navigationTargets).at(-1);
  }
  setActiveNavigation(activeView);
}

let navigationFrame = null;
function scheduleNavigationSync() {
  if (navigationFrame !== null) return;
  navigationFrame = window.requestAnimationFrame(() => {
    navigationFrame = null;
    syncNavigationToScroll();
  });
}

document.querySelectorAll(".nav-item[data-view]").forEach((button) => {
  button.addEventListener("click", () => navigateTo(button.dataset.view));
});
document.getElementById("mobile-nav").addEventListener("change", (event) => navigateTo(event.target.value));
window.addEventListener("scroll", scheduleNavigationSync, { passive: true });
window.addEventListener("resize", scheduleNavigationSync);
scheduleNavigationSync();

document.getElementById("generate-insight").addEventListener("click", async () => {
  if (!state.analysis) {
    showError(new Error("请先完成一次示例或 CSV 分析"));
    return;
  }
  clearError();
  setBusy(true, "正在生成汇总洞察");
  try {
    const result = await generateInsight(state.analysis, state.settings.aiMaxRetries || 0);
    state.insight = result;
    renderInsightResult(result);
    persistCurrentHistory();
    setStatus("success", "洞察已生成", result.fallbackReason?.message || "AI 仅解释后端汇总，没有重新计算指标。 ");
  } catch (error) {
    showError(error);
  } finally {
    setBusy(false);
  }
});

document.getElementById("generate-report").addEventListener("click", async () => {
  if (!state.analysis) {
    showError(new Error("请先完成一次示例或 CSV 分析"));
    return;
  }
  clearError();
  setBusy(true, "正在生成运营周报");
  try {
    const reportType = document.getElementById("report-type").value;
    const result = await generateReport(state.analysis, reportType, state.settings.aiMaxRetries || 0);
    document.getElementById("report-editor").value = result.content.markdown;
    state.report = { markdown: result.content.markdown };
    state.settings.reportType = reportType;
    persistCurrentHistory();
    document.getElementById("report-source").textContent = `${result.source === "ai" ? "AI 生成" : "规则模板生成"}${result.fallbackReason ? `：${result.fallbackReason.message}` : ""}。你可以继续编辑。`;
    setStatus("success", "周报已生成", "编辑内容只保留在当前浏览器页面，不会被自动覆盖。 ");
  } catch (error) {
    showError(error);
  } finally {
    setBusy(false);
  }
});

document.getElementById("copy-report").addEventListener("click", async () => {
  const editor = document.getElementById("report-editor");
  if (!editor.value) return showError(new Error("请先生成周报"));
  try {
    await navigator.clipboard.writeText(editor.value);
    setStatus("success", "周报已复制", "可粘贴到文档或沟通工具中。 ");
  } catch (_error) {
    editor.select();
    document.execCommand("copy");
    setStatus("success", "周报已复制", "已使用浏览器兼容复制方式。 ");
  }
});

document.getElementById("download-report").addEventListener("click", () => {
  const content = document.getElementById("report-editor").value;
  if (!content) return showError(new Error("请先生成周报"));
  const url = URL.createObjectURL(new Blob([content], { type: "text/markdown;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "OpsPilot-运营周报.md";
  link.click();
  URL.revokeObjectURL(url);
});

let reportSaveTimer;
document.getElementById("report-editor").addEventListener("input", (event) => {
  window.clearTimeout(reportSaveTimer);
  reportSaveTimer = window.setTimeout(() => {
    if (!state.analysis) return;
    state.report = { markdown: event.target.value };
    persistCurrentHistory();
  }, 300);
});

settingsForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!state.analysis) return showError(new Error("请先完成一次分析"));
  const values = new FormData(settingsForm);
  const name = String(values.get("projectName") || "").trim() || state.projectName;
  state.projectName = name;
  renameRecord(state.projectId, name);
  const validStatuses = String(values.get("validStatuses") || "")
    .split(",")
    .map((value) => value.trim().toLowerCase())
    .filter(Boolean);
  state.settings = {
    ...state.settings,
    validStatuses,
    declineThreshold: Number(values.get("declineThreshold")),
    aovChangeThreshold: Number(values.get("aovChangeThreshold")),
    qualityThreshold: Number(values.get("qualityThreshold")),
    reportType: values.get("reportType"),
    aiMaxRetries: Number(values.get("aiMaxRetries")),
  };
  if (!state.file) {
    persistCurrentHistory();
    return showError(new Error("项目名称已保存在本地；重新计算口径需要再次选择原始 CSV"));
  }
  runAnalysis(state.settings);
});

document.getElementById("reopen-mapping").addEventListener("click", () => {
  if (!state.file || !state.preview) return showError(new Error("字段映射修改需要重新选择原始 CSV"));
  renderMapping(state.preview);
  Object.entries(state.mapping).forEach(([field, column]) => {
    const select = document.querySelector(`#mapping-grid select[name="${field}"]`);
    if (select) select.value = column;
  });
  showWizardStep(2);
  dialog.showModal();
});

function initializeClientId() {
  const key = "opspilot.clientId";
  let clientId = window.localStorage.getItem(key);
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(clientId || "")) {
    clientId = crypto.randomUUID();
    window.localStorage.setItem(key, clientId);
  }
  state.clientId = clientId;
}

initializeClientId();
renderHistory();

getJson("/api/health")
  .then((health) => {
    document.getElementById("service-status").textContent = "服务已就绪";
    state.historyBackend = health.historyBackend;
    document.getElementById("sync-status").textContent = health.historyBackend === "mysql" ? "MySQL 同步已启用" : "仅本地";
    if (health.historyBackend === "mysql") {
      listRemoteHistory(state.clientId)
        .then((data) => {
          data.records.forEach((record) => saveRecord(record));
          renderHistory();
        })
        .catch(() => { document.getElementById("sync-status").textContent = "MySQL 暂不可用，仅本地"; });
    }
  })
  .catch(() => {
    const service = document.getElementById("service-status");
    service.textContent = "服务正在启动或不可用";
    service.classList.add("offline");
  });
