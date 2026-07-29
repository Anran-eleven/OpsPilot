import assert from "node:assert/strict";
import {
  deleteRecord,
  readStore,
  renameRecord,
  saveRecord,
} from "../../static/js/history-store.js";

class MemoryStorage {
  values = new Map();
  getItem(key) { return this.values.get(key) ?? null; }
  setItem(key, value) { this.values.set(key, String(value)); }
  removeItem(key) { this.values.delete(key); }
}

const storage = new MemoryStorage();
storage.setItem("opspilot.history", "broken-json");
assert.deepEqual(readStore(storage), { schemaVersion: 1, projects: [], maxRecords: 20 });

for (let index = 0; index < 22; index += 1) {
  saveRecord({
    projectId: `project-${index}`,
    name: `项目 ${index}`,
    analysis: { metrics: { totalSales: { value: index } } },
    updatedAt: new Date(2026, 0, index + 1).toISOString(),
  }, storage);
}
assert.equal(readStore(storage).projects.length, 20);
assert.equal(readStore(storage).projects[0].projectId, "project-21");

saveRecord({
  projectId: "project-21",
  name: "更新名称",
  analysis: { metrics: { totalSales: { value: 99 } } },
  rawCsv: "must-not-store",
  previewRows: [{ secret: true }],
  updatedAt: new Date(2026, 1, 1).toISOString(),
}, storage);
assert.equal(readStore(storage).projects.length, 20);
assert.equal(readStore(storage).projects[0].name, "更新名称");
assert.equal("rawCsv" in readStore(storage).projects[0], false);

renameRecord("project-21", "人工重命名", storage);
assert.equal(readStore(storage).projects[0].name, "人工重命名");
deleteRecord("project-21", storage);
assert.equal(readStore(storage).projects.some((item) => item.projectId === "project-21"), false);

console.log("history-store tests passed");
