-- 002_spec_amendments.sql
-- Bổ sung chuẩn hóa theo SPEC_UNIFIED.md v2.1:
-- 1. Vai trò thứ 5: data_ops
-- 2. course_versions.is_active
-- 3. quiz_attempts.max_score
-- 4. telemetry_events.lesson_id & schema_version (KHÔNG thêm CHECK event_timestamp <= created_at ở tầng DB)

INSERT INTO roles (role_id, description) VALUES
    ('data_ops', 'Kỹ sư vận hành dữ liệu giám sát pipeline, manifest và quarantine')
ON CONFLICT (role_id) DO NOTHING;

ALTER TABLE course_versions
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE quiz_attempts
    ADD COLUMN IF NOT EXISTS max_score DECIMAL(5,2) NOT NULL DEFAULT 10.00 CHECK (max_score > 0);

ALTER TABLE telemetry_events
    ADD COLUMN IF NOT EXISTS lesson_id VARCHAR(50) REFERENCES lessons(lesson_id),
    ADD COLUMN IF NOT EXISTS schema_version VARCHAR(20) NOT NULL DEFAULT '1.0.0';

CREATE INDEX IF NOT EXISTS idx_telemetry_lesson ON telemetry_events (lesson_id);
