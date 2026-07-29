const STORAGE_KEY = "opspilot.history";
const DEFAULT_STORE = Object.freeze({ schemaVersion: 1, projects: [], maxRecords: 20 });
const ANALYSIS_KEYS = [
  "status",
  "meta",
  "mapping",
  "settings",
  "metrics",
  "trend",
  "channels",
  "products",
  "funnel",
  "comparisons",
  "quality",
  "modules",
  "anomalies",
];

function emptyStore() {
  return { schemaVersion: 1, projects: [], maxRecords: 20 };
}

function clone(value) {
  return value == null ? value : JSON.parse(JSON.stringify(value));
}

function sanitizeAnalysis(analysis) {
  if (!analysis || typeof analysis !== "object" || Array.isArray(analysis)) return null;
  return Object.fromEntries(
    ANALYSIS_KEYS.filter((key) => Object.hasOwn(analysis, key)).map((key) => [key, clone(analysis[key])]),
  );
}

function sanitizeRecord(record) {
  if (!record || typeof record !== "object" || !record.projectId || !record.analysis) {
    throw new Error("历史记录缺少项目编号或分析汇总");
  }
  return {
    projectId: String(record.projectId),
    name: String(record.name || "未命名分析").slice(0, 120),
    mapping: clone(record.mapping || {}),
    settings: clone(record.settings || {}),
    analysis: sanitizeAnalysis(record.analysis),
    insight: clone(record.insight || null),
    report: record.report ? { markdown: String(record.report.markdown || "").slice(0, 100000) } : null,
    createdAt: record.createdAt || new Date().toISOString(),
    updatedAt: record.updatedAt || new Date().toISOString(),
  };
}

export function readStore(storage = window.localStorage) {
  try {
    const parsed = JSON.parse(storage.getItem(STORAGE_KEY));
    if (parsed?.schemaVersion !== 1 || !Array.isArray(parsed.projects)) return emptyStore();
    return {
      schemaVersion: 1,
      projects: parsed.projects.filter((item) => item?.projectId && item?.analysis).slice(0, 20),
      maxRecords: 20,
    };
  } catch (_error) {
    return emptyStore();
  }
}

function writeStore(store, storage) {
  storage.setItem(STORAGE_KEY, JSON.stringify(store));
  return store;
}

export function saveRecord(record, storage = window.localStorage) {
  const safe = sanitizeRecord(record);
  const store = readStore(storage);
  const projects = store.projects.filter((item) => item.projectId !== safe.projectId);
  projects.push(safe);
  projects.sort((left, right) => String(right.updatedAt).localeCompare(String(left.updatedAt)));
  store.projects = projects.slice(0, store.maxRecords);
  return writeStore(store, storage);
}

export function renameRecord(projectId, name, storage = window.localStorage) {
  const store = readStore(storage);
  const project = store.projects.find((item) => item.projectId === projectId);
  if (!project) return false;
  project.name = String(name || "").trim().slice(0, 120) || project.name;
  project.updatedAt = new Date().toISOString();
  store.projects.sort((left, right) => String(right.updatedAt).localeCompare(String(left.updatedAt)));
  writeStore(store, storage);
  return true;
}

export function deleteRecord(projectId, storage = window.localStorage) {
  const store = readStore(storage);
  const length = store.projects.length;
  store.projects = store.projects.filter((item) => item.projectId !== projectId);
  writeStore(store, storage);
  return store.projects.length !== length;
}

export function getRecord(projectId, storage = window.localStorage) {
  return readStore(storage).projects.find((item) => item.projectId === projectId) || null;
}

