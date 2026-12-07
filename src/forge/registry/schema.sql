-- Registry data only. LangGraph checkpoints use their own checkpointer tables.
-- UUIDs and UTC timestamps are stored as TEXT; JSON is stored as validated TEXT.

CREATE TABLE IF NOT EXISTS tools (
    tool_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tool_versions (
    tool_id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version > 0),
    description TEXT NOT NULL,
    tags TEXT NOT NULL CHECK (json_valid(tags) AND json_type(tags) = 'array'),
    input_schema TEXT NOT NULL CHECK (json_valid(input_schema) AND json_type(input_schema) = 'object'),
    output_schema TEXT NOT NULL CHECK (json_valid(output_schema) AND json_type(output_schema) = 'object'),
    source_code TEXT NOT NULL,
    code_hash TEXT NOT NULL CHECK (length(code_hash) = 64),
    tool_hash TEXT NOT NULL CHECK (length(tool_hash) = 64),
    status TEXT NOT NULL CHECK (status IN (
        'CANDIDATE', 'QUARANTINED', 'TESTING', 'VALIDATED',
        'APPROVED', 'ACTIVE', 'REJECTED', 'REVOKED', 'DEPRECATED'
    )),
    created_at TEXT NOT NULL,
    parent_version INTEGER,
    origin_run_id TEXT,
    validation_report_id TEXT,
    approval_id TEXT,
    policy_version TEXT NOT NULL,
    runner_version TEXT NOT NULL,
    dependencies TEXT NOT NULL DEFAULT '[]'
        CHECK (json_valid(dependencies) AND json_type(dependencies) = 'array'),
    resolved_dependencies TEXT
        CHECK (resolved_dependencies IS NULL OR (
            json_valid(resolved_dependencies) AND json_type(resolved_dependencies) = 'array'
        )),
    runtime_version TEXT NOT NULL,
    environment_id TEXT CHECK (environment_id IS NULL OR length(environment_id) = 64),
    PRIMARY KEY (tool_id, version),
    FOREIGN KEY (tool_id) REFERENCES tools(tool_id),
    FOREIGN KEY (tool_id, parent_version) REFERENCES tool_versions(tool_id, version)
);

CREATE INDEX IF NOT EXISTS idx_tool_versions_status ON tool_versions(status);
CREATE INDEX IF NOT EXISTS idx_tool_versions_tool_hash ON tool_versions(tool_hash);

CREATE TABLE IF NOT EXISTS validation_reports (
    report_id TEXT PRIMARY KEY,
    tool_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    artifact_hash TEXT NOT NULL CHECK (length(artifact_hash) = 64),
    environment_id TEXT,
    resolved_dependencies TEXT
        CHECK (resolved_dependencies IS NULL OR (
            json_valid(resolved_dependencies) AND json_type(resolved_dependencies) = 'array'
        )),
    static_findings TEXT NOT NULL CHECK (json_valid(static_findings) AND json_type(static_findings) = 'array'),
    test_suite_id TEXT NOT NULL,
    cases TEXT NOT NULL CHECK (json_valid(cases) AND json_type(cases) = 'array'),
    outcomes TEXT NOT NULL CHECK (json_valid(outcomes) AND json_type(outcomes) = 'array'),
    policy_version TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('PASS', 'FAIL')),
    created_at TEXT NOT NULL,
    FOREIGN KEY (tool_id, version) REFERENCES tool_versions(tool_id, version)
);

CREATE INDEX IF NOT EXISTS idx_validation_reports_version
    ON validation_reports(tool_id, version, created_at);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    tool_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    artifact_hash TEXT NOT NULL CHECK (length(artifact_hash) = 64),
    report_id TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('APPROVE', 'REJECT')),
    created_at TEXT NOT NULL,
    UNIQUE (tool_id, version),
    FOREIGN KEY (tool_id, version) REFERENCES tool_versions(tool_id, version),
    FOREIGN KEY (report_id) REFERENCES validation_reports(report_id)
);

CREATE TABLE IF NOT EXISTS execution_requests (
    execution_id TEXT PRIMARY KEY,
    tool_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    artifact_hash TEXT NOT NULL CHECK (length(artifact_hash) = 64),
    environment_id TEXT,
    input_data TEXT CHECK (input_data IS NULL OR (
        json_valid(input_data) AND json_type(input_data) = 'object'
    )),
    purpose TEXT NOT NULL CHECK (purpose IN ('TEST', 'USE')),
    policy_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (tool_id, version) REFERENCES tool_versions(tool_id, version)
);

CREATE INDEX IF NOT EXISTS idx_execution_requests_version
    ON execution_requests(tool_id, version, created_at);

CREATE TABLE IF NOT EXISTS execution_results (
    execution_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    output TEXT CHECK (output IS NULL OR (
        json_valid(output) AND json_type(output) = 'object'
    )),
    exit_code INTEGER,
    preparation_ms INTEGER CHECK (preparation_ms IS NULL OR preparation_ms >= 0),
    duration_ms INTEGER NOT NULL CHECK (duration_ms >= 0),
    timeout INTEGER NOT NULL CHECK (timeout IN (0, 1)),
    oom INTEGER NOT NULL CHECK (oom IN (0, 1)),
    bounded_logs TEXT NOT NULL,
    error_type TEXT,
    error_category TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (execution_id) REFERENCES execution_requests(execution_id)
);

CREATE TABLE IF NOT EXISTS episodes (
    run_id TEXT PRIMARY KEY,
    task_summary TEXT NOT NULL,
    tool_id TEXT,
    version INTEGER,
    environment_id TEXT,
    outcome TEXT NOT NULL,
    duration_ms INTEGER NOT NULL CHECK (duration_ms >= 0),
    tokens INTEGER NOT NULL CHECK (tokens >= 0),
    error_category TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (tool_id, version) REFERENCES tool_versions(tool_id, version)
);
