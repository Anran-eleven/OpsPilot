async function parseResponse(response) {
  let payload;
  try {
    payload = await response.json();
  } catch (_error) {
    throw new Error("服务返回了无法识别的响应");
  }
  if (!response.ok || payload.success === false) {
    const error = new Error(payload.error?.message || `请求失败（${response.status}）`);
    error.code = payload.error?.code || "REQUEST_FAILED";
    error.details = payload.error?.details || {};
    throw error;
  }
  return payload.data ?? payload;
}

export async function getJson(url) {
  return parseResponse(await fetch(url, { headers: { Accept: "application/json" } }));
}

export async function previewCsv(file) {
  const body = new FormData();
  body.append("file", file);
  return parseResponse(await fetch("/api/preview", { method: "POST", body }));
}

export async function analyzeCsv(file, mapping, settings = {}) {
  const body = new FormData();
  body.append("file", file);
  body.append("mapping", JSON.stringify(mapping));
  body.append("settings", JSON.stringify(settings));
  return parseResponse(await fetch("/api/analyze", { method: "POST", body }));
}

async function postJson(url, payload) {
  return parseResponse(
    await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload),
    }),
  );
}

export function generateInsight(summary, maxRetries = 0) {
  return postJson("/api/ai/insight", { summary, maxRetries });
}

export function generateReport(summary, reportType, maxRetries = 0) {
  return postJson("/api/ai/report", { summary, reportType, maxRetries });
}

function historyHeaders(clientId, json = false) {
  return {
    Accept: "application/json",
    "X-OpsPilot-Client-ID": clientId,
    ...(json ? { "Content-Type": "application/json" } : {}),
  };
}

export async function listRemoteHistory(clientId) {
  return parseResponse(await fetch("/api/history", { headers: historyHeaders(clientId) }));
}

export async function saveRemoteHistory(clientId, record) {
  return parseResponse(await fetch("/api/history", { method: "POST", headers: historyHeaders(clientId, true), body: JSON.stringify(record) }));
}

export async function renameRemoteHistory(clientId, projectId, name) {
  return parseResponse(await fetch(`/api/history/${encodeURIComponent(projectId)}`, { method: "PATCH", headers: historyHeaders(clientId, true), body: JSON.stringify({ name }) }));
}

export async function deleteRemoteHistory(clientId, projectId) {
  return parseResponse(await fetch(`/api/history/${encodeURIComponent(projectId)}`, { method: "DELETE", headers: historyHeaders(clientId) }));
}
