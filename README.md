# OpsPilot

> 将一份字段不统一的 CSV，转换为口径明确、可追溯的运营指标、异常线索和可编辑周报。

OpsPilot 是面向数据运营、产品运营和经营分析岗位的单文件 CSV 分析工作台。无需注册即可使用示例数据；用户 CSV 只在 Flask 请求内存中完成校验、ETL 与聚合，核心指标全部由 Python 后端确定性计算。

## 在线演示

| 入口 | 当前状态 |
| --- | --- |
| Render 在线 Demo | [打开 OpsPilot 公网演示](https://opspilot-o5kj.onrender.com) |
| 1–2 分钟演示视频 | [观看 1 分 33 秒完整流程](https://github.com/Anran-eleven/OpsPilot/releases/tag/v1.0.0) |
| 本地运行 | `http://127.0.0.1:5000` |

> 免费实例闲置后可能冷启动，请预留约 1 分钟。
>
> 【真实完成状态】公开演示版已部署并通过线上冒烟；真实 AI 供应商尚未使用凭据联调，也尚未获得真实业务验证。

## 三步体验

1. 点击“使用示例数据”，查看前 20 行预览与自动字段建议。
2. 确认日期、订单编号和支付金额映射，选择有效订单口径。
3. 生成指标、趋势、渠道、商品、漏斗、规则异常和可编辑周报。

完整演示路径无需账号，目标在 3 分钟内完成。

## 项目截图

### 数据概览

点击下方截图可观看 1 分 33 秒在线演示：

[![OpsPilot 桌面端数据概览](docs/assets/dashboard-desktop.png)](https://github.com/Anran-eleven/OpsPilot/releases/tag/v1.0.0)

<table>
  <tr>
    <td width="68%">
      <strong>字段映射向导</strong><br>
      <a href="docs/assets/mapping-wizard.png"><img src="docs/assets/mapping-wizard.png" alt="字段映射向导"></a>
    </td>
    <td width="32%">
      <strong>390px 移动端</strong><br>
      <a href="docs/assets/dashboard-mobile.png"><img src="docs/assets/dashboard-mobile.png" alt="移动端数据概览"></a>
    </td>
  </tr>
</table>

## 核心流程

```mermaid
flowchart LR
    A[示例或单文件 CSV] --> B[预览与字段映射]
    B --> C[内存 ETL]
    C --> D[确定性指标与周期对比]
    D --> E[ECharts 与规则异常]
    E --> F[洞察与可编辑周报]
    F --> G[localStorage 聚合历史]
```

- 示例数据和用户上传复用同一分析服务链。
- 日期、渠道和商品筛选会重新调用后端，前端不自行计算指标。
- AI 只解释后端白名单聚合；不可用时自动回退到规则模板。
- MySQL 是可选匿名汇总增强，失败时不影响 localStorage 和核心分析。

## 指标口径

| 指标 | 后端口径 |
| --- | --- |
| 总销售额 | 去重后有效订单支付金额之和 |
| 有效订单 | 去重后的有效订单编号数量 |
| 支付用户 | 有效订单中的去重用户数；缺少用户字段时不可用 |
| 平均客单价 | 总销售额 ÷ 有效订单数 |
| 转化率 | 支付次数 ÷ 访问次数；缺少漏斗字段时不可用 |
| 复购率 | 购买不少于 2 次的用户数 ÷ 支付用户数 |
| 周期对比 | 当前周期与上一相同时长周期比较 |

默认分析数据中最新 18 个日历日，支持显式日期、渠道和商品筛选。状态字段存在时默认仅保留 `paid`、`completed`；不存在时按金额大于 0 判断并显示口径提示。

## 测试与质量

当前可核验结果（2026-07-29）：

- Python 全量测试：`54 passed, 2 skipped`；跳过项为默认关闭的 MySQL 集成测试
- 服务、路由和仓库覆盖率：`89%`
- 隔离 MySQL 8.4 真实 CRUD 集成：`2 passed`
- 原生 JavaScript 历史与趋势轴测试：通过
- Playwright 本地与 Render 公网完整流程：1440、768、390px，无控制台错误和关键横向溢出
- Render 公网 API：首页、健康检查、示例模式、20 行预览、非法扩展名和 5MB 限制通过

```powershell
# 生产依赖与 Python 测试
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q

# 可选开发依赖与浏览器冒烟
python -m pip install -r requirements-dev.txt
python tools\run_browser_smoke.py

# 如果系统没有 Chrome，先安装 Playwright Chromium
python -m playwright install chromium

# 原生 JavaScript 测试（Node 仅用于测试，不参与生产构建）
node tests\js\history_store.test.mjs
node tests\js\charts.test.mjs

# 工作区隔离 MySQL 3307 集成
python tools\run_mysql_integration.py
```

浏览器工具也可验收公开地址：

```powershell
python tools\run_browser_smoke.py --base-url https://opspilot-o5kj.onrender.com
```

## 本地运行

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
flask --app app run --debug
```

访问 `http://127.0.0.1:5000`，点击“使用示例数据”即可开始。

## CSV 支持范围

- 单个 `.csv`，最大 5MB、最多 50,000 行。
- 编码读取顺序：UTF-8-SIG、UTF-8、GB18030。
- 必需字段：日期、订单编号、支付金额。
- 可选字段：用户、渠道、商品、状态、访问/加购/结算/支付漏斗。
- 拒绝空文件、非法结构、重复原始表头和重复字段映射。
- 清洗顺序包含日期/金额转换、状态过滤、有效记录优先去重和质量统计。

## 隐私边界

- 上传内容通过 `FileStorage.read()` 进入内存，不调用 `save()`，不创建上传临时文件。
- 原始 CSV、订单明细和用户级明细不写入 MySQL、localStorage 或日志。
- AI 请求由后端重新组装，只包含周期、指标、分组摘要、漏斗、质量和规则异常。
- API Key 与数据库密码只从环境变量读取；`.env`、日志和本地 MySQL 数据目录均被 Git 忽略。
- 前端动态文本使用安全文本节点，API 带 CSP 等安全响应头。

## 技术栈

- 前端：HTML5、CSS3、原生 JavaScript、本地 Apache ECharts 5.6.0
- 后端：Python 3.11、Flask 3.1.3、pandas 2.3.3
- 历史：localStorage；可选 MySQL 8 + 参数化 PyMySQL
- 测试：pytest、pytest-cov、原生 Node JS 测试、Python Playwright
- 部署：Gunicorn、Render Blueprint、`/api/health`，公网演示已发布

## 可选 AI 与 MySQL

AI 使用 OpenAI 兼容接口，但不绑定厂商。未配置、超时、限流、非 2xx、非法 JSON、指标改写或自由文本数字越界时，接口返回规则模板结果并说明降级原因。

MySQL 只保存匿名项目元数据、设置、聚合指标、异常、洞察和周报。公网演示默认关闭 MySQL，使用 localStorage；本地隔离实例和集成测试说明见 [实施与验收记录](docs/IMPLEMENTATION_PLAN.md)。

## 真实完成状态

- 【现状】示例模式、CSV 上传、字段映射、内存 ETL、确定性指标、筛选、异常、规则洞察、周报和本地历史已实现。
- 【现状】本机隔离 MySQL 8.4 匿名汇总 CRUD 已通过集成测试。
- 【现状】Render 公网演示已发布，线上 API 与 1440、768、390px 浏览器完整流程已通过。
- 【计划实现/待验证】真实 AI 供应商尚未使用凭据联调，公网演示默认展示规则降级。
- 【计划实现/待验证】尚未完成 3–5 位目标用户的任务验证，因此不声称真实业务效果。
- 【暂不实现】账号系统、多文件关联、原始明细持久化、Hadoop/Spark 集群和自动营销执行。

## 展示与反馈材料

- [1–2 分钟演示脚本](docs/DEMO_SCRIPT.md)
- [用户验证记录模板](docs/USER_FEEDBACK_TEMPLATE.md)
- [分阶段实施与验收记录](docs/IMPLEMENTATION_PLAN.md)
- [MySQL 学习指南](docs/MYSQL_LEARNING_GUIDE.md)

当前面试表述：“公开演示版已部署；AI 默认使用规则降级，真实供应商调用尚未验证。”
