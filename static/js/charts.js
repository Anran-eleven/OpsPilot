const instances = new Map();
const palette = ["#7161ef", "#8f82f6", "#5d9cec", "#72c6a2", "#f2b66d", "#df7590"];

function chartFor(id) {
  const element = document.getElementById(id);
  if (!element || !window.echarts) return null;
  if (!instances.has(id)) instances.set(id, window.echarts.init(element));
  return instances.get(id);
}

function emptyOption(message) {
  return {
    graphic: {
      type: "text",
      left: "center",
      top: "middle",
      style: { text: message, fill: "#85859a", fontSize: 13 },
    },
  };
}

function setOption(id, option, emptyMessage) {
  const chart = chartFor(id);
  if (!chart) return;
  chart.clear();
  chart.setOption(option || emptyOption(emptyMessage), true);
}

export function renderCharts(result) {
  const trend = result.trend || [];
  setOption(
    "trend-chart",
    trend.length
      ? {
          color: palette,
          tooltip: { trigger: "axis" },
          legend: { data: ["销售额", "订单量"], bottom: 0 },
          grid: { left: 52, right: 72, top: 24, bottom: 48 },
          xAxis: { type: "category", data: trend.map((item) => item.date), axisLabel: { hideOverlap: true } },
          yAxis: [
            { type: "value", name: "销售额（元）" },
            {
              type: "value",
              name: "订单量（单）",
              min: 0,
              minInterval: 1,
              max: ({ max }) => Math.max(1, Math.ceil(max * 1.2)),
              axisLabel: { formatter: "{value} 单" },
            },
          ],
          series: [
            { name: "销售额", type: "line", smooth: true, symbolSize: 6, areaStyle: { opacity: 0.08 }, data: trend.map((item) => item.sales) },
            { name: "订单量", type: "bar", yAxisIndex: 1, barMaxWidth: 18, data: trend.map((item) => item.orders) },
          ],
        }
      : null,
    "当前周期没有趋势数据",
  );

  const channels = result.channels || [];
  setOption(
    "channel-chart",
    channels.length
      ? {
          color: palette,
          tooltip: { trigger: "item", formatter: "{b}<br/>销售额：¥{c}" },
          series: [{ type: "pie", radius: ["44%", "72%"], center: ["50%", "47%"], label: { formatter: "{b}\n{d}%" }, data: channels.map((item) => ({ name: item.name, value: item.sales })) }],
        }
      : null,
    result.modules?.channel?.unavailableReason || "当前周期没有渠道数据",
  );

  const products = result.products || [];
  setOption(
    "product-chart",
    products.length
      ? {
          color: [palette[0]],
          tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
          grid: { left: 92, right: 24, top: 16, bottom: 28 },
          xAxis: { type: "value" },
          yAxis: { type: "category", inverse: true, data: products.map((item) => item.name), axisLabel: { width: 76, overflow: "truncate" } },
          series: [{ type: "bar", data: products.map((item) => item.sales), barMaxWidth: 18, itemStyle: { borderRadius: [0, 5, 5, 0] } }],
        }
      : null,
    result.modules?.product?.unavailableReason || "当前周期没有商品数据",
  );

  const funnelLabels = { visitCount: "访问", cartCount: "加购", checkoutCount: "结算", payCount: "支付" };
  const funnel = result.funnel || [];
  setOption(
    "funnel-chart",
    funnel.length
      ? {
          color: palette,
          tooltip: { trigger: "item", formatter: "{b}：{c}" },
          series: [{ type: "funnel", left: "8%", width: "84%", top: 16, bottom: 12, sort: "descending", gap: 3, label: { formatter: "{b}  {c}" }, data: funnel.map((item) => ({ name: funnelLabels[item.stage] || item.stage, value: item.value })) }],
        }
      : null,
    result.modules?.funnel?.unavailableReason || "当前周期没有漏斗数据",
  );
}

export function resizeCharts() {
  instances.forEach((chart) => chart.resize());
}
