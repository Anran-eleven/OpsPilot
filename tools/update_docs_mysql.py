from pathlib import Path

from docx import Document


APPENDICES = {
    "BRD": (
        "附录B：可选 MySQL 范围补充",
        [
            "【计划实现】浏览器 localStorage 仍是无需登录体验的主历史存储。配置 MySQL 后，系统可以匿名浏览器 UUID 为边界同步去标识化项目汇总。",
            "【计划实现】MySQL 只保存项目元数据、设置、字段映射、聚合指标、异常、洞察和周报；原始 CSV、预览行及用户级明细不得入库。数据库不可用时必须回退 localStorage，且不得阻断示例、上传或分析。",
        ],
    ),
    "C4": (
        "附录B：可选 MySQL 容器补充",
        [
            "【计划实现】在现有容器边界外增加可选 MySQL 8 数据存储。浏览器使用匿名 UUID 调用 Flask 历史接口，Flask 通过参数化 SQL 保存去标识化汇总。",
            "【计划实现】localStorage 继续承担即时本地历史；MySQL 仅作为可选镜像。MySQL 未配置、超时或不可用时，Flask 分析容器与规则降级路径保持可用。",
        ],
    ),
    "详细设计": (
        "附录C：可选 MySQL 详细设计补充",
        [
            "【计划实现】新增 MYSQL_HISTORY_ENABLED、MYSQL_HOST、MYSQL_PORT、MYSQL_DATABASE、MYSQL_USER、MYSQL_PASSWORD 和 MYSQL_SSL_CA 配置，默认关闭。",
            "【计划实现】新增 GET/POST /api/history 与 PATCH/DELETE /api/history/<projectId>。请求使用 X-OpsPilot-Client-ID 匿名 UUID；每个 UUID 最多保存20条汇总记录。",
            "【计划实现】opspilot_projects 以 (client_id, project_id) 为主键，JSON 字段只保存 mapping、settings、analysis、insight 和 report。MySQL 失败返回统一错误并由前端保留 localStorage 结果。",
            "【计划实现】测试必须覆盖参数化 CRUD、20条上限、非法 UUID、数据库未配置、数据库不可用和核心分析不受影响。",
        ],
    ),
}


def append_scope(path: Path) -> None:
    key = next(key for key in APPENDICES if key in path.name)
    title, paragraphs = APPENDICES[key]
    document = Document(path)
    if any(paragraph.text.strip() == title for paragraph in document.paragraphs):
        return
    document.add_heading(title, level=1)
    for text in paragraphs:
        document.add_paragraph(text, style="List Bullet")
    document.save(path)


for document_path in Path(".").glob("*.docx"):
    append_scope(document_path)

