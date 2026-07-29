# OpsPilot MySQL 学习指南

本指南以 OpsPilot 当前实现为准，帮助你从项目代码中理解 MySQL 的完整工作流程。它不会把 MySQL 改造成业务主库：分析仍在 Flask 内存中执行，浏览器 localStorage 仍是默认历史记录；MySQL 只作为可选的匿名聚合历史存储。

## 1. 先明确数据边界

一次 CSV 分析的原始文件、预览行、订单明细和用户级明细都不写入 MySQL、localStorage 或日志。进入历史存储的只有：

- 项目名称与匿名客户端 ID；
- 字段映射和分析设置；
- 聚合指标、趋势与分组摘要；
- 数据质量信息、异常、洞察和周报。

这条边界让项目可在不保存原始业务数据的前提下恢复一个分析结果。重新分析仍需要用户重新选择 CSV。

## 2. 表结构、主键和索引

打开 `database/schema.sql`，项目使用一张表 `opspilot_projects`：

| 设计 | 用途 |
| --- | --- |
| `client_id CHAR(36)` | 浏览器生成的匿名 UUID，用于隔离不同客户端。 |
| `project_id CHAR(36)` | 一条历史项目记录的 UUID。 |
| `(client_id, project_id)` 复合主键 | 同一客户端内项目唯一；所有读取、重命名和删除都必须同时带上 `client_id`。 |
| `*_json JSON` | 保存经后端白名单清洗后的映射、设置、聚合分析、洞察和周报。 |
| `created_at`、`updated_at DATETIME(6)` | 保存创建和最近更新时间，微秒精度避免排序歧义。 |
| `idx_opspilot_projects_updated (client_id, updated_at)` | 支持按匿名客户端筛选并按最近更新时间读取历史。 |

可以在隔离实例中执行以下查询，观察某个客户端的历史记录：

```sql
SELECT project_id, name, updated_at
FROM opspilot_projects
WHERE client_id = '你的匿名 UUID'
ORDER BY updated_at DESC, project_id DESC
LIMIT 20;
```

## 3. MySQL 如何被启用和连接

配置集中在 `config.py`，其值来自环境变量；`.env.example` 只提供模板，真实密码不能提交到仓库。

| 环境变量 | 作用 |
| --- | --- |
| `MYSQL_HISTORY_ENABLED` | 总开关。默认 `false`，未开启时应用只使用 localStorage。 |
| `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE` | 数据库地址和库名。 |
| `MYSQL_USER`、`MYSQL_PASSWORD` | 应用账号凭据。 |
| `MYSQL_SSL_CA` | 可选 CA 文件；设置后 PyMySQL 使用 TLS。 |
| `MYSQL_CONNECT_TIMEOUT_SECONDS` | 连接超时，默认 3 秒，避免历史同步拖慢核心分析。 |

`repositories/mysql_history_repository.py` 的 `_connect()` 使用 `PyMySQL`、`utf8mb4` 和 `DictCursor` 建立短连接。每次操作都会在 `finally` 中关闭连接；读写超时被限制为 5 秒。

## 4. 从浏览器到数据库的写入流程

```mermaid
flowchart LR
  A["浏览器生成匿名 client_id"] --> B["localStorage 先保存聚合历史"]
  B --> C["POST /api/history"]
  C --> D["sanitize_record 白名单清洗"]
  D --> E["参数化 PyMySQL upsert"]
  E --> F["opspilot_projects"]
  E --> G["失败：返回未同步"]
  G --> B
```

`routes/history.py` 从 `X-OpsPilot-Client-ID` 读取 UUID；`services/history_service.py` 验证 UUID，并只允许规定的字段和长度进入存储。之后仓库通过 `INSERT ... ON DUPLICATE KEY UPDATE` 实现幂等保存。

所有来自请求的数据都以 `%s` 参数传入 `cursor.execute()`，而不是拼接 SQL 字符串。这让项目名称等外部输入无法改变 SQL 结构。

## 5. CRUD、隔离和事务

历史接口保持不变：

| 接口 | 行为 |
| --- | --- |
| `GET /api/history` | 读取当前匿名客户端最近 20 条历史。 |
| `POST /api/history` | 清洗后新增或更新一条历史记录。 |
| `PATCH /api/history/<project_id>` | 仅重命名当前匿名客户端自己的记录。 |
| `DELETE /api/history/<project_id>` | 仅删除当前匿名客户端自己的记录。 |

保存流程在一个事务中完成两步：先 upsert，再删除当前 `client_id` 下 20 条以外的旧记录。任何一步异常都会回滚，所以不会出现“新记录写入了但裁剪失败”的半完成状态。重命名和删除也在成功后提交，异常时回滚。

## 6. MySQL 关闭或不可用时

MySQL 是增强能力，不是分析链路的依赖：

- `MYSQL_HISTORY_ENABLED=false` 或配置不完整时，历史接口返回 `enabled: false`；写入还会返回 `synced: false` 与 `MYSQL_DISABLED`。
- MySQL 连接或执行异常由 Flask 统一处理为 `HISTORY_BACKEND_UNAVAILABLE`。
- 浏览器已先保存 localStorage，因此 CSV 预览、ETL、指标、图表和本地历史不会因此中断。

## 7. 用测试验证理解

在项目根目录执行：

```powershell
# 仓库行为、参数化与历史 API
python -m pytest tests/test_mysql_repository.py tests/test_history_api.py -q

# 启动隔离 MySQL 8.4 并执行真实 CRUD、客户端隔离和 20 条裁剪测试
python tools/run_mysql_integration.py
```

验证时应重点观察：

1. 测试名称如何覆盖参数化输入、客户端隔离和 CRUD；
2. 同一个 `project_id` 对同一客户端的重复保存为何变成更新；
3. 第 21 条历史写入后，最旧记录为何会被删除；
4. MySQL 关闭时，历史 API 的返回为何仍是成功响应。

## 学习完成标准

- 能解释每个表字段、复合主键和索引的用途；
- 能沿着 `routes/history.py`、`services/history_service.py` 和仓库代码说明一次保存请求；
- 能说明参数化 SQL、事务裁剪和客户端条件各自解决的问题；
- 能运行隔离 MySQL 集成测试，并读懂其 CRUD、隔离和裁剪验证；
- 能说明为什么 MySQL 故障不会阻断 OpsPilot 的核心 CSV 分析。
