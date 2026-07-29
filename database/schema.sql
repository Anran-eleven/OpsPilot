CREATE TABLE IF NOT EXISTS opspilot_projects (
    client_id CHAR(36) NOT NULL,
    project_id CHAR(36) NOT NULL,
    name VARCHAR(120) NOT NULL,
    mapping_json JSON NOT NULL,
    settings_json JSON NOT NULL,
    analysis_json JSON NOT NULL,
    insight_json JSON NULL,
    report_json JSON NULL,
    created_at DATETIME(6) NOT NULL,
    updated_at DATETIME(6) NOT NULL,
    PRIMARY KEY (client_id, project_id),
    INDEX idx_opspilot_projects_updated (client_id, updated_at)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

