-- 001_initial_schema.sql
-- Kịch bản khởi tạo CSDL PostgreSQL chuẩn 3NF cho Campus Learning Analytics (LMS OLTP)
-- Lưu ý: Không đặt CHECK (event_timestamp <= created_at) ở tầng DB để tránh rollback do lệch đồng hồ máy khách;
-- chuẩn hóa event_timestamp = LEAST(client_timestamp, NOW()) được thực thi tại Backend LMS.

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. PHÂN HỆ NGƯỜI DÙNG & PHÂN QUYỀN
CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS roles (
    role_id VARCHAR(50) PRIMARY KEY,
    description TEXT
);

INSERT INTO roles (role_id, description) VALUES
    ('student', 'Học sinh tham gia các môn học THPT'),
    ('instructor', 'Giáo viên quản lý môn học và xem báo cáo lớp phụ trách'),
    ('analyst', 'Chuyên viên phân tích đào tạo xem báo cáo toàn trường'),
    ('admin', 'Quản trị viên hệ thống')
ON CONFLICT (role_id) DO NOTHING;

CREATE TABLE IF NOT EXISTS user_roles (
    user_id UUID REFERENCES users(user_id) ON DELETE CASCADE,
    role_id VARCHAR(50) REFERENCES roles(role_id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, role_id)
);

CREATE TABLE IF NOT EXISTS student_profiles (
    user_id UUID PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    student_code VARCHAR(50) UNIQUE NOT NULL,
    cohort VARCHAR(20) NOT NULL,
    major VARCHAR(100) NOT NULL,
    class_name VARCHAR(100) NOT NULL
);

CREATE TABLE IF NOT EXISTS instructor_profiles (
    user_id UUID PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    faculty VARCHAR(100) NOT NULL,
    academic_title VARCHAR(50)
);

-- 2. PHÂN HỆ MÔN HỌC & NỘI DUNG
CREATE TABLE IF NOT EXISTS courses (
    course_id VARCHAR(50) PRIMARY KEY,
    course_name VARCHAR(255) NOT NULL,
    instructor_id UUID REFERENCES users(user_id),
    department VARCHAR(100) NOT NULL,
    is_published BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS course_versions (
    course_version_id VARCHAR(50) PRIMARY KEY,
    course_id VARCHAR(50) NOT NULL REFERENCES courses(course_id) ON DELETE CASCADE,
    version_label VARCHAR(50) NOT NULL,
    effective_from DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS modules (
    module_id VARCHAR(50) PRIMARY KEY,
    course_version_id VARCHAR(50) NOT NULL REFERENCES course_versions(course_version_id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    order_index INT NOT NULL,
    UNIQUE (course_version_id, order_index)
);

CREATE TABLE IF NOT EXISTS lessons (
    lesson_id VARCHAR(50) PRIMARY KEY,
    module_id VARCHAR(50) NOT NULL REFERENCES modules(module_id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    lesson_type VARCHAR(20) NOT NULL CHECK (lesson_type IN ('video', 'quiz', 'reading')),
    order_index INT NOT NULL,
    is_mandatory BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (module_id, order_index)
);

CREATE TABLE IF NOT EXISTS video_assets (
    video_id VARCHAR(50) PRIMARY KEY,
    lesson_id VARCHAR(50) UNIQUE NOT NULL REFERENCES lessons(lesson_id) ON DELETE CASCADE,
    duration_seconds INT NOT NULL CHECK (duration_seconds > 0),
    stream_url TEXT NOT NULL
);

-- 3. PHÂN HỆ NGÂN HÀNG CÂU HỎI & ĐÁNH GIÁ
CREATE TABLE IF NOT EXISTS quizzes (
    quiz_id VARCHAR(50) PRIMARY KEY,
    lesson_id VARCHAR(50) UNIQUE NOT NULL REFERENCES lessons(lesson_id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    time_limit_minutes INT NOT NULL DEFAULT 30,
    pass_percentage INT NOT NULL DEFAULT 70 CHECK (pass_percentage BETWEEN 0 AND 100),
    max_attempts INT NOT NULL DEFAULT 3
);

CREATE TABLE IF NOT EXISTS questions (
    question_id VARCHAR(50) PRIMARY KEY,
    quiz_id VARCHAR(50) NOT NULL REFERENCES quizzes(quiz_id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    question_type VARCHAR(20) NOT NULL DEFAULT 'single_choice',
    order_index INT NOT NULL,
    UNIQUE (quiz_id, order_index)
);

CREATE TABLE IF NOT EXISTS question_options (
    option_id VARCHAR(50) PRIMARY KEY,
    question_id VARCHAR(50) NOT NULL REFERENCES questions(question_id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    is_correct BOOLEAN NOT NULL DEFAULT FALSE,
    order_index INT NOT NULL,
    UNIQUE (question_id, order_index)
);

-- 4. PHÂN HỆ ĐĂNG KÝ & TIẾN TRÌNH
CREATE TABLE IF NOT EXISTS enrollments (
    enrollment_id VARCHAR(50) PRIMARY KEY,
    student_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    course_id VARCHAR(50) NOT NULL REFERENCES courses(course_id),
    course_version_id VARCHAR(50) NOT NULL REFERENCES course_versions(course_version_id),
    enrolled_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed', 'dropped')),
    UNIQUE (student_id, course_version_id)
);

CREATE TABLE IF NOT EXISTS lesson_progress (
    progress_id BIGSERIAL PRIMARY KEY,
    enrollment_id VARCHAR(50) NOT NULL REFERENCES enrollments(enrollment_id) ON DELETE CASCADE,
    lesson_id VARCHAR(50) NOT NULL REFERENCES lessons(lesson_id),
    status VARCHAR(20) NOT NULL DEFAULT 'not_started' CHECK (status IN ('not_started', 'in_progress', 'completed')),
    watch_time_seconds INT NOT NULL DEFAULT 0,
    completed_at TIMESTAMPTZ,
    UNIQUE (enrollment_id, lesson_id)
);

CREATE TABLE IF NOT EXISTS quiz_attempts (
    attempt_id VARCHAR(50) PRIMARY KEY,
    enrollment_id VARCHAR(50) NOT NULL REFERENCES enrollments(enrollment_id) ON DELETE CASCADE,
    quiz_id VARCHAR(50) NOT NULL REFERENCES quizzes(quiz_id),
    attempt_number INT NOT NULL,
    score DECIMAL(5,2) NOT NULL,
    is_passed BOOLEAN NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    submitted_at TIMESTAMPTZ NOT NULL,
    UNIQUE (enrollment_id, quiz_id, attempt_number)
);

CREATE TABLE IF NOT EXISTS attempt_answers (
    id BIGSERIAL PRIMARY KEY,
    attempt_id VARCHAR(50) NOT NULL REFERENCES quiz_attempts(attempt_id) ON DELETE CASCADE,
    question_id VARCHAR(50) NOT NULL REFERENCES questions(question_id),
    selected_option_id VARCHAR(50) NOT NULL REFERENCES question_options(option_id),
    is_correct BOOLEAN NOT NULL
);

-- 5. PHÂN HỆ SỰ KIỆN TELEMETRY (OUTBOX BUFFER)
CREATE TABLE IF NOT EXISTS telemetry_events (
    event_id VARCHAR(64) PRIMARY KEY,
    event_type VARCHAR(50) NOT NULL,
    enrollment_id VARCHAR(50) NOT NULL REFERENCES enrollments(enrollment_id),
    student_id VARCHAR(50) NOT NULL,
    course_id VARCHAR(50) NOT NULL,
    course_version_id VARCHAR(50) NOT NULL,
    payload JSONB NOT NULL,
    event_timestamp TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_exported BOOLEAN NOT NULL DEFAULT FALSE
);

-- CHỈ MỤC TỐI ƯU HÓA TRUY VẤN
CREATE INDEX IF NOT EXISTS idx_telemetry_exported ON telemetry_events (is_exported, created_at);
CREATE INDEX IF NOT EXISTS idx_telemetry_timestamp ON telemetry_events (event_timestamp);
CREATE INDEX IF NOT EXISTS idx_enrollment_student ON enrollments (student_id);
CREATE INDEX IF NOT EXISTS idx_enrollment_course ON enrollments (course_id, course_version_id);
CREATE INDEX IF NOT EXISTS idx_progress_enrollment ON lesson_progress (enrollment_id);
CREATE INDEX IF NOT EXISTS idx_attempts_enrollment ON quiz_attempts (enrollment_id, quiz_id);
