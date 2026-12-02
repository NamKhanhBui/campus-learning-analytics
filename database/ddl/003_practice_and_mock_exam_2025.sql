-- 003_practice_and_mock_exam_2025.sql
-- Mở rộng 9 bảng cho Ngân hàng câu hỏi 3 dạng GDPT 2018 (Khối 10, 11, 12),
-- Khu Luyện tập độc lập, Bài tập tương tác trong Video (kiểu Prep),
-- Phòng Thi (Giữa kỳ, Học kỳ, Thi thử THPT Quốc gia 2025) và Giám sát chống gian lận.
-- Hoàn toàn mang tính bổ sung: không sửa/xóa cấu trúc các bảng cũ quizzes, questions, quiz_attempts.

-- 1. NGÂN HÀNG CÂU HỎI ĐA DẠNG THỨC (GDPT 2018 — KHỐI 10, 11, 12)
CREATE TABLE IF NOT EXISTS bank_questions (
    question_id VARCHAR(64) PRIMARY KEY,
    course_id VARCHAR(50) NOT NULL REFERENCES courses(course_id) ON DELETE CASCADE,
    grade_level VARCHAR(8) NOT NULL CHECK (grade_level IN ('10', '11', '12')),
    module_id VARCHAR(50) REFERENCES modules(module_id) ON DELETE SET NULL,
    lesson_id VARCHAR(50) REFERENCES lessons(lesson_id) ON DELETE SET NULL,
    topic VARCHAR(120) NOT NULL,
    difficulty VARCHAR(24) NOT NULL CHECK (
        difficulty IN ('recognition', 'comprehension', 'application', 'high_application')
    ),
    question_format VARCHAR(24) NOT NULL CHECK (
        question_format IN ('multiple_choice', 'true_false_4', 'short_answer')
    ),
    track_tag VARCHAR(24) NOT NULL DEFAULT 'common' CHECK (
        track_tag IN ('common', 'cs_track', 'applied_track')
    ),
    stem TEXT NOT NULL,
    metadata_json JSONB NOT NULL,
    answer_key_json JSONB NOT NULL,
    explanation TEXT NOT NULL,
    created_by UUID REFERENCES users(user_id) ON DELETE SET NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE bank_questions
    ADD COLUMN IF NOT EXISTS lesson_id VARCHAR(50) REFERENCES lessons(lesson_id) ON DELETE SET NULL;

-- 2. KHU LUYỆN TẬP ĐỘC LẬP
CREATE TABLE IF NOT EXISTS practice_sessions (
    session_id VARCHAR(64) PRIMARY KEY,
    student_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    course_id VARCHAR(50) REFERENCES courses(course_id) ON DELETE SET NULL,
    grade_level VARCHAR(8) CHECK (grade_level IS NULL OR grade_level IN ('10', '11', '12')),
    mode VARCHAR(24) NOT NULL DEFAULT 'standard' CHECK (mode IN ('standard', 'wrong_retry')),
    filter_json JSONB NOT NULL,
    question_ids_json JSONB NOT NULL,
    total_questions INT NOT NULL DEFAULT 0 CHECK (total_questions >= 0),
    correct_count INT NOT NULL DEFAULT 0 CHECK (correct_count >= 0),
    started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS practice_answers (
    id BIGSERIAL PRIMARY KEY,
    session_id VARCHAR(64) NOT NULL REFERENCES practice_sessions(session_id) ON DELETE CASCADE,
    question_id VARCHAR(64) NOT NULL REFERENCES bank_questions(question_id) ON DELETE CASCADE,
    submitted_answer_json JSONB NOT NULL,
    is_correct BOOLEAN NOT NULL,
    partial_score DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    answered_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (session_id, question_id)
);

-- 3. BÀI TẬP TƯƠNG TÁC TRONG VIDEO BÀI GIẢNG (KIỂU PREP)
CREATE TABLE IF NOT EXISTS video_checkpoints (
    checkpoint_id VARCHAR(64) PRIMARY KEY,
    video_id VARCHAR(50) NOT NULL REFERENCES video_assets(video_id) ON DELETE CASCADE,
    question_id VARCHAR(64) NOT NULL REFERENCES bank_questions(question_id) ON DELETE CASCADE,
    trigger_seconds INT NOT NULL CHECK (trigger_seconds > 0),
    is_required BOOLEAN NOT NULL DEFAULT TRUE,
    retry_allowed BOOLEAN NOT NULL DEFAULT TRUE,
    order_index INT NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (video_id, trigger_seconds)
);

CREATE TABLE IF NOT EXISTS video_checkpoint_attempts (
    attempt_id VARCHAR(64) PRIMARY KEY,
    checkpoint_id VARCHAR(64) NOT NULL REFERENCES video_checkpoints(checkpoint_id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    last_answer_json JSONB NOT NULL,
    is_correct BOOLEAN NOT NULL,
    score_awarded DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    attempts_count INT NOT NULL DEFAULT 1,
    completed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (checkpoint_id, student_id)
);

-- 4. PHÒNG THI ĐỊNH KỲ & THI THỬ THPT QUỐC GIA 2025
CREATE TABLE IF NOT EXISTS mock_exam_templates (
    exam_id VARCHAR(64) PRIMARY KEY,
    course_id VARCHAR(50) NOT NULL REFERENCES courses(course_id) ON DELETE CASCADE,
    grade_level VARCHAR(8) NOT NULL CHECK (grade_level IN ('10', '11', '12')),
    exam_type VARCHAR(24) NOT NULL CHECK (exam_type IN ('midterm', 'semester', 'thpt_qg_2025')),
    semester_term VARCHAR(16),
    title VARCHAR(255) NOT NULL,
    subject_code VARCHAR(32) NOT NULL,
    duration_minutes INT NOT NULL CHECK (duration_minutes > 0),
    part1_count INT NOT NULL DEFAULT 0 CHECK (part1_count >= 0),
    part2_count INT NOT NULL DEFAULT 0 CHECK (part2_count >= 0),
    part3_count INT NOT NULL DEFAULT 0 CHECK (part3_count >= 0),
    scoring_rules_json JSONB NOT NULL,
    max_violations INT NOT NULL DEFAULT 3 CHECK (max_violations BETWEEN 1 AND 10),
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    lesson_id VARCHAR(50) REFERENCES lessons(lesson_id) ON DELETE SET NULL,
    created_by UUID REFERENCES users(user_id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (exam_type <> 'thpt_qg_2025' OR grade_level = '12')
);

CREATE TABLE IF NOT EXISTS mock_exam_questions (
    id BIGSERIAL PRIMARY KEY,
    exam_id VARCHAR(64) NOT NULL REFERENCES mock_exam_templates(exam_id) ON DELETE CASCADE,
    question_id VARCHAR(64) NOT NULL REFERENCES bank_questions(question_id) ON DELETE CASCADE,
    part_number INT NOT NULL CHECK (part_number IN (1, 2, 3)),
    order_index INT NOT NULL,
    points_weight DECIMAL(5,2) NOT NULL DEFAULT 0.25,
    track_tag VARCHAR(24) NOT NULL DEFAULT 'common' CHECK (
        track_tag IN ('common', 'cs_track', 'applied_track')
    ),
    UNIQUE (exam_id, order_index),
    UNIQUE (exam_id, question_id)
);

CREATE TABLE IF NOT EXISTS mock_exam_sessions (
    session_id VARCHAR(64) PRIMARY KEY,
    exam_id VARCHAR(64) NOT NULL REFERENCES mock_exam_templates(exam_id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    enrollment_id VARCHAR(50) REFERENCES enrollments(enrollment_id) ON DELETE SET NULL,
    selected_track VARCHAR(24) CHECK (
        selected_track IS NULL OR selected_track IN ('cs_track', 'applied_track')
    ),
    question_order_json JSONB NOT NULL,
    option_shuffle_json JSONB NOT NULL,
    draft_answers_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(32) NOT NULL DEFAULT 'in_progress' CHECK (
        status IN ('in_progress', 'submitted', 'auto_submitted_timeout', 'auto_submitted_violation')
    ),
    violation_count INT NOT NULL DEFAULT 0 CHECK (violation_count >= 0),
    started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMPTZ NOT NULL,
    submitted_at TIMESTAMPTZ,
    total_score DECIMAL(5,2),
    score_breakdown_json JSONB
);

-- 5. NHẬT KÝ GIÁM SÁT CHỐNG GIAN LẬN (IMMUTABLE AUDIT LOG)
CREATE TABLE IF NOT EXISTS exam_violations (
    violation_id BIGSERIAL PRIMARY KEY,
    session_id VARCHAR(64) NOT NULL REFERENCES mock_exam_sessions(session_id) ON DELETE CASCADE,
    violation_type VARCHAR(48) NOT NULL,
    detail_json JSONB NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- CHỈ MỤC TỐI ƯU TRUY VẤN
CREATE INDEX IF NOT EXISTS idx_bank_course_grade_fmt ON bank_questions (course_id, grade_level, question_format, is_active);
CREATE INDEX IF NOT EXISTS idx_practice_student_time ON practice_sessions (student_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_vcp_video_sec ON video_checkpoints (video_id, trigger_seconds);
CREATE INDEX IF NOT EXISTS idx_vcp_attempt_stu ON video_checkpoint_attempts (student_id, checkpoint_id);
CREATE INDEX IF NOT EXISTS idx_mock_tpl_grade_type ON mock_exam_templates (grade_level, exam_type, course_id);
CREATE INDEX IF NOT EXISTS idx_mock_sess_student ON mock_exam_sessions (student_id, exam_id, status);
CREATE INDEX IF NOT EXISTS idx_exam_violations_sess ON exam_violations (session_id, occurred_at);
