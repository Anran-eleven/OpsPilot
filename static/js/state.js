export const state = {
  file: null,
  preview: null,
  mapping: {},
  settings: {},
  analysis: null,
  projectId: null,
  projectName: "",
  insight: null,
  report: null,
  historyBackend: "local",
  clientId: null,
  wizardStep: 1,
  filterOptions: { channels: [], products: [] },
};

export function resetAnalysisInput(file) {
  state.file = file;
  state.preview = null;
  state.mapping = {};
  state.settings = {};
  state.projectId = globalThis.crypto?.randomUUID?.() || `local-${Date.now()}`;
  state.projectName = file?.name?.replace(/\.csv$/i, "") || "未命名分析";
  state.createdAt = new Date().toISOString();
  state.insight = null;
  state.report = null;
  state.wizardStep = 1;
}
