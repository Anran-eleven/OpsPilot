import assert from "node:assert/strict";

const options = new Map();

globalThis.document = {
  getElementById(id) {
    return { id };
  },
};
globalThis.window = {
  echarts: {
    init(element) {
      return {
        clear() {},
        resize() {},
        setOption(option) {
          options.set(element.id, option);
        },
      };
    },
  },
};

const { renderCharts } = await import("../../static/js/charts.js");

renderCharts({
  trend: [
    { date: "2026-06-01", sales: 558, orders: 4 },
    { date: "2026-06-02", sales: 466, orders: 4 },
  ],
  channels: [],
  products: [],
  funnel: [],
  modules: {},
});

const trendOption = options.get("trend-chart");
const orderAxis = trendOption.yAxis[1];

assert.equal(orderAxis.name, "订单量（单）");
assert.equal(orderAxis.minInterval, 1);
assert.equal(orderAxis.axisLabel.formatter, "{value} 单");
assert.equal(orderAxis.max({ max: 4 }), 5);
assert.equal(trendOption.series[1].yAxisIndex, 1);
assert.deepEqual(trendOption.series[1].data, [4, 4]);

console.log("trend chart axis tests passed");
