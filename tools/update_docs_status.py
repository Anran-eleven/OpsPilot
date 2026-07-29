from pathlib import Path

from docx import Document


STATUS_APPENDICES = {
    "BRD": (
        "附录C：V1.0 实施状态（2026-07-19）",
        [
            "【现状】示例数据与单文件 CSV 已形成上传预览、字段映射、质量确认、内存 ETL、确定性指标、规则异常和动态页面闭环。",
            "【现状】AI 仅接收后端白名单聚合；无配置或响应异常时使用规则模板。运营周报支持简洁版、详细版、编辑、复制和 Markdown 下载。",
            "【现状】浏览器 localStorage 保存最多20条聚合历史；MySQL 匿名历史 API 与参数化仓库已实现。当前开发机通过 Git 忽略的环境配置启用隔离 MySQL 8.4.10（127.0.0.1:3307），真实 CRUD 集成测试已通过。",
            "【计划实现/待验证】真实 AI 供应商、Render 公开地址和外部 MySQL 尚未使用真实凭据联调。仓库在未配置 MySQL 环境变量时仍回退到 localStorage，MySQL 失败不阻断核心流程。",
        ],
    ),
    "C4": (
        "附录C：V1.0 实施状态（2026-07-19）",
        [
            "【现状】Flask 单体同时提供静态页面与 REST API；前端使用原生 JavaScript 和本地 ECharts，分析服务使用 pandas 在请求内存中处理 DataFrame。",
            "【现状】上传、预览、映射、ETL、指标、异常、AI/规则周报和历史路由均已按组件边界实现；原始 CSV 不进入仓库、MySQL 或 AI 组件。",
            "【现状】localStorage 先保存汇总历史；当前开发机的 MySQL 组件已通过 MYSQL_HISTORY_ENABLED=true 启用，并以匿名客户端 UUID 隔离聚合记录。隔离 MySQL 8.4.10 仅监听 127.0.0.1:3307。",
            "【计划实现/待验证】Gunicorn/Render 配置已准备但未线上部署；真实 AI 与外部 MySQL 的网络边界尚未联调。仓库未配置 MySQL 时仍使用 localStorage。",
        ],
    ),
    "详细设计": (
        "附录D：V1.0 实施状态（2026-07-19）",
        [
            "【现状】已实现 GET /api/health、GET /api/demo、POST /api/preview、POST /api/analyze、POST /api/ai/insight、POST /api/ai/report，以及四个 /api/history 路由。",
            "【现状】CSV 校验支持 5MB、50,000行、UTF-8-SIG、UTF-8、GB18030；ETL 按无效字段与状态过滤后再按订单编号保留最后一条有效记录。",
            "【现状】指标对象返回值、显示值、单位、公式、依赖、可用状态与不可用原因；筛选、周期对比、规则异常与质量评分均由后端计算。",
            "【现状】测试覆盖文件边界、映射、ETL、指标、异常、AI 成功/降级、历史隔离、参数化 SQL、统一错误、响应安全头、JS 历史存储与多宽度浏览器流程；本机 3307 隔离 MySQL 真实 CRUD 集成测试已通过。",
            "【计划实现/待验证】真实 AI、Render 线上冒烟和外部 MySQL 集成待凭据与可用环境。当前本地 MySQL 只保存去标识化汇总，不保存原始 CSV 或用户级明细。",
        ],
    ),
}


def append_status(path: Path) -> None:
    key = next(key for key in STATUS_APPENDICES if key in path.name)
    title, paragraphs = STATUS_APPENDICES[key]
    document = Document(path)
    for index, paragraph in enumerate(document.paragraphs):
        if paragraph.text.strip() != title:
            continue
        for offset, text in enumerate(paragraphs, start=1):
            target = document.paragraphs[index + offset]
            target.text = text
            target.style = "List Bullet"
        document.save(path)
        return
    document.add_page_break()
    document.add_heading(title, level=1)
    for text in paragraphs:
        document.add_paragraph(text, style="List Bullet")
    document.save(path)


for document_path in Path(__file__).resolve().parents[1].glob("*.docx"):
    append_status(document_path)
