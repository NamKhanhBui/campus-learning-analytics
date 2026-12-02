"""Seed realistic Vietnamese THPT (GDPT 2018) data into PostgreSQL LMS OLTP.

Generates:
- 1,000 students distributed across grades 10, 11, 12 (classes 10A1..12D4)
- 10 instructors + 1 analyst + 1 data_ops + 1 admin
- 20 GDPT 2018 courses across 5 departments with textbook course_versions
  (Kết nối tri thức, Chân trời sáng tạo, Cánh Diều)
- 100 lessons (video, reading, quiz with is_mandatory flags)
- 50 quizzes with authentic THPT questions & 4 options each
- Grade-aligned enrollments + initial Outbox telemetry_events sample
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import asyncpg

# Allow importing Argon2id hasher from apps/lms-api
ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "apps" / "lms-api"))
from app.core.security import hash_password  # noqa: E402

HO_VN = [
    "Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ",
    "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Đinh", "Trương",
]
DEM_NAM = ["Văn", "Minh", "Đức", "Quốc", "Anh", "Hoàng", "Gia", "Tuấn", "Hữu", "Nhật"]
TEN_NAM = ["An", "Bình", "Cường", "Dũng", "Đạt", "Hải", "Hùng", "Huy", "Khanh", "Khoa", "Long", "Nam", "Phong", "Quân", "Sơn", "Thắng", "Thành", "Trung", "Tú", "Việt"]
DEM_NU = ["Thị", "Ngọc", "Minh", "Thu", "Phương", "Thanh", "Khánh", "Bảo", "Gia", "Hoài"]
TEN_NU = ["Anh", "Chi", "Diệp", "Dung", "Giang", "Hà", "Hạnh", "Hiền", "Hoa", "Hương", "Lan", "Linh", "Ly", "Mai", "My", "Nga", "Ngân", "Nhi", "Nhung", "Phương", "Quỳnh", "Tâm", "Thảo", "Trang", "Trinh", "Uyên", "Vân", "Vy", "Yến"]

CLASSES_BY_GRADE = {
    10: ["10A1", "10A2", "10A3", "10A4", "10D1", "10D2", "10D3", "10D4"],
    11: ["11A1", "11A2", "11A3", "11A4", "11D1", "11D2", "11D3", "11D4"],
    12: ["12A1", "12A2", "12A3", "12A4", "12D1", "12D2", "12D3", "12D4"],
}

COHORT_BY_GRADE = {10: "K2026", 11: "K2025", 12: "K2024"}

COURSES_SPEC = [
    # (course_id, course_name, department, grade, instructor_idx, versions)
    ("TOAN10", "Toán 10 — Đại số, Tổ hợp & Hình học", "Tổ Toán - Tin", 10, 0, [("KNTT", "Kết nối tri thức"), ("CTST", "Chân trời sáng tạo")]),
    ("TOAN11", "Toán 11 — Lượng giác, Dãy số & Đạo hàm", "Tổ Toán - Tin", 11, 0, [("KNTT", "Kết nối tri thức")]),
    ("TOAN12", "Toán 12 — Giải tích & Hình học Không gian Oxyz", "Tổ Toán - Tin", 12, 1, [("KNTT", "Kết nối tri thức"), ("CD", "Cánh Diều")]),
    ("VAN10", "Ngữ văn 10 — Văn học Dân gian & Trung đại", "Tổ Ngữ văn", 10, 2, [("KNTT", "Kết nối tri thức")]),
    ("VAN11", "Ngữ văn 11 — Văn học Hiện đại & Nghị luận", "Tổ Ngữ văn", 11, 2, [("CTST", "Chân trời sáng tạo")]),
    ("VAN12", "Ngữ văn 12 — Tác phẩm Văn học & Ôn thi THPT", "Tổ Ngữ văn", 12, 3, [("KNTT", "Kết nối tri thức"), ("CD", "Cánh Diều")]),
    ("ANH10", "Tiếng Anh 10 — Global Success", "Tổ Ngoại ngữ", 10, 4, [("KNTT", "Kết nối tri thức")]),
    ("ANH11", "Tiếng Anh 11 — Global Success", "Tổ Ngoại ngữ", 11, 4, [("KNTT", "Kết nối tri thức")]),
    ("ANH12", "Tiếng Anh 12 — Luyện kỹ năng & Đề thi THPT", "Tổ Ngoại ngữ", 12, 5, [("KNTT", "Kết nối tri thức"), ("CTST", "Chân trời sáng tạo")]),
    ("SU10", "Lịch sử 10 — Lịch sử Thế giới & Việt Nam Cổ - Trung đại", "Tổ Khoa học Xã hội", 10, 6, [("KNTT", "Kết nối tri thức")]),
    ("SU11", "Lịch sử 11 — Lịch sử Cận đại & Bảo vệ Tổ quốc", "Tổ Khoa học Xã hội", 11, 6, [("CD", "Cánh Diều")]),
    ("SU12", "Lịch sử 12 — Lịch sử Việt Nam Hiện đại 1945–nay", "Tổ Khoa học Xã hội", 12, 7, [("KNTT", "Kết nối tri thức")]),
    ("LY11", "Vật lý 11 — Dao động, Sóng & Điện trường", "Tổ Khoa học Tự nhiên", 11, 8, [("KNTT", "Kết nối tri thức")]),
    ("LY12", "Vật lý 12 — Vật lý Nhiệt, Từ trường & Hạt nhân", "Tổ Khoa học Tự nhiên", 12, 8, [("KNTT", "Kết nối tri thức"), ("CTST", "Chân trời sáng tạo")]),
    ("HOA11", "Hóa học 11 — Cân bằng Hóa học & Hợp chất Hữu cơ", "Tổ Khoa học Tự nhiên", 11, 9, [("KNTT", "Kết nối tri thức")]),
    ("HOA12", "Hóa học 12 — Este - Lipit, Polime & Kim loại", "Tổ Khoa học Tự nhiên", 12, 9, [("CD", "Cánh Diều")]),
    ("SINH12", "Sinh học 12 — Di truyền học & Tiến hóa", "Tổ Khoa học Tự nhiên", 12, 9, [("KNTT", "Kết nối tri thức")]),
    ("TIN11", "Tin học 11 — Cơ sở dữ liệu & Giải thuật cơ bản", "Tổ Toán - Tin", 11, 1, [("KNTT", "Kết nối tri thức")]),
    ("TIN12", "Tin học 12 — Khoa học Máy tính & Mạng nâng cao", "Tổ Toán - Tin", 12, 1, [("KNTT", "Kết nối tri thức")]),
    ("GDKTPL11", "Giáo dục Kinh tế & Pháp luật 11", "Tổ Khoa học Xã hội", 11, 7, [("CD", "Cánh Diều")]),
]

INSTRUCTORS_SPEC = [
    ("gv.toan01@thpt.edu.vn", "Thầy Trần Đức Minh", "Tổ Toán - Tin", "Thạc sĩ"),
    ("gv.toantin02@thpt.edu.vn", "Cô Nguyễn Thị Thu Hà", "Tổ Toán - Tin", "Thạc sĩ"),
    ("gv.van01@thpt.edu.vn", "Cô Lê Ngọc Phương", "Tổ Ngữ văn", "Cử nhân"),
    ("gv.van02@thpt.edu.vn", "Thầy Phạm Quốc Hùng", "Tổ Ngữ văn", "Thạc sĩ"),
    ("gv.anh01@thpt.edu.vn", "Cô Vũ Thanh Mai", "Tổ Ngoại ngữ", "Thạc sĩ"),
    ("gv.anh02@thpt.edu.vn", "Cô Hoàng Khánh Linh", "Tổ Ngoại ngữ", "Cử nhân"),
    ("gv.su01@thpt.edu.vn", "Thầy Đặng Văn Dũng", "Tổ Khoa học Xã hội", "Cử nhân"),
    ("gv.xh02@thpt.edu.vn", "Cô Bùi Thị Lan Anh", "Tổ Khoa học Xã hội", "Thạc sĩ"),
    ("gv.ly01@thpt.edu.vn", "Thầy Dương Minh Tuấn", "Tổ Khoa học Tự nhiên", "Thạc sĩ"),
    ("gv.hoasinh02@thpt.edu.vn", "Cô Đỗ Thu Thảo", "Tổ Khoa học Tự nhiên", "Thạc sĩ"),
]

QUESTION_TEMPLATES = {
    "TOAN": (
        "Cho hàm số y = x^3 - 3x + 2. Giá trị cực đại của hàm số đã cho bằng bao nhiêu?",
        [("4", True), ("0", False), ("-2", False), ("2", False)],
    ),
    "VAN": (
        "Trong văn học hiện thực phê phán giai đoạn 1930–1945, giá trị nhân đạo cốt lõi thể hiện rõ nhất qua khía cạnh nào?",
        [
            ("Đồng cảm sâu sắc với số phận bi kịch của người lao động nghèo", True),
            ("Ca ngợi cuộc sống xa hoa của tầng lớp quý tộc", False),
            ("Mô tả thuần túy cảnh vật thiên nhiên tách rời con người", False),
            ("Chỉ ghi chép biên niên sự kiện hành chính", False),
        ],
    ),
    "ANH": (
        "Choose the correct form to complete the sentence: 'By the time the teacher arrived, the students ______ the experiment.'",
        [("had completed", True), ("complete", False), ("are completing", False), ("will complete", False)],
    ),
    "SU": (
        "Thắng lợi nào của quân và dân ta đã kết thúc cuộc kháng chiến chống thực dân Pháp (1945–1954)?",
        [
            ("Chiến thắng Điện Biên Phủ năm 1954", True),
            ("Chiến dịch Việt Bắc Thu - Đông năm 1947", False),
            ("Chiến dịch Biên giới Thu - Đông năm 1950", False),
            ("Tổng khởi nghĩa Cách mạng tháng Tám năm 1945", False),
        ],
    ),
    "LY": (
        "Một con lắc lò xo dao động điều hòa với tần số góc ω = 10 rad/s và biên độ A = 4 cm. Tốc độ cực đại của vật bằng bao nhiêu?",
        [("40 cm/s", True), ("400 cm/s", False), ("2,5 cm/s", False), ("10 cm/s", False)],
    ),
    "HOA": (
        "Thủy phân hoàn toàn este etyl axetat (CH3COOC2H5) trong dung dịch NaOH đun nóng thu được muối nào sau đây?",
        [("CH3COONa", True), ("HCOONa", False), ("C2H5COONa", False), ("CH3OH", False)],
    ),
    "SINH": (
        "Trong cấu trúc của phân tử ADN mạch kép, loại đơn phân nào liên kết bổ sung với Ađênin (A)?",
        [("Timin (T)", True), ("Guanin (G)", False), ("Xitôzin (X)", False), ("Uraxin (U)", False)],
    ),
    "TIN": (
        "Trong cơ sở dữ liệu quan hệ, câu lệnh SQL nào dùng để lọc các bản ghi trước khi thực hiện nhóm (GROUP BY)?",
        [("WHERE", True), ("HAVING", False), ("ORDER BY", False), ("LIMIT", False)],
    ),
    "GDKTPL": (
        "Trong nền kinh tế thị trường, quy luật nào yêu cầu tổng giá trị hàng hóa trao đổi phải phù hợp với thời gian lao động xã hội cần thiết?",
        [("Quy luật giá trị", True), ("Quy luật cạnh tranh độc quyền", False), ("Quy luật đầu cơ", False), ("Quy luật lạm phát", False)],
    ),
}


def get_dsn() -> str:
    raw = os.getenv(
        "DATABASE_URL",
        "postgresql://cla_user:cla_secret_2026@localhost:5432/campus_lms",
    )
    return raw.replace("postgresql+asyncpg://", "postgresql://")


def _major_for_class(class_name: str) -> str:
    if "A1" in class_name or "A2" in class_name:
        return "Tự nhiên (Lý-Hóa-Sinh-Tin)"
    if "A3" in class_name or "A4" in class_name:
        return "Tự nhiên - Công nghệ"
    return "Xã hội (Sử-Địa-GDKT&PL)"


def _subject_key(course_id: str) -> str:
    for prefix in ("TOAN", "VAN", "ANH", "SU", "LY", "HOA", "SINH", "TIN", "GDKTPL"):
        if course_id.startswith(prefix):
            return prefix
    return "TOAN"


def _vietnamese_name(rng: random.Random) -> str:
    ho = rng.choice(HO_VN)
    if rng.random() < 0.5:
        return f"{ho} {rng.choice(DEM_NAM)} {rng.choice(TEN_NAM)}"
    return f"{ho} {rng.choice(DEM_NU)} {rng.choice(TEN_NU)}"


async def seed_all(dsn: str | None = None) -> dict[str, int]:
    rng = random.Random(20261020)
    conn = await asyncpg.connect(dsn or get_dsn())
    try:
        existing_students = await conn.fetchval("SELECT COUNT(*) FROM student_profiles;")
        if existing_students and existing_students >= 1000:
            return {"status_already_seeded": 1, "students": int(existing_students)}

        student_pw_hash = hash_password("HocSinh@2026")
        staff_pw_hash = hash_password("GiaoVien@2026")
        admin_pw_hash = hash_password("QuanTri@2026")
        now_utc = datetime.now(timezone.utc)

        async with conn.transaction():
            # 1. Seed Staff Users (Admin, Analyst, Data Ops, 10 Instructors)
            staff_users = [
                (uuid.uuid4(), "admin@thpt.edu.vn", admin_pw_hash, "Nguyễn Hoàng Long", "admin", None),
                (uuid.uuid4(), "analyst@thpt.edu.vn", staff_pw_hash, "Lê Thị Minh Ngọc", "analyst", None),
                (uuid.uuid4(), "dataops@thpt.edu.vn", staff_pw_hash, "Phạm Quang Huy", "data_ops", None),
            ]
            instructor_ids: list[uuid.UUID] = []
            for email, name, faculty, title in INSTRUCTORS_SPEC:
                uid = uuid.uuid4()
                instructor_ids.append(uid)
                staff_users.append((uid, email, staff_pw_hash, name, "instructor", (faculty, title)))

            await conn.executemany(
                """
                INSERT INTO users (user_id, email, password_hash, full_name, is_active, created_at, updated_at)
                VALUES ($1, $2, $3, $4, TRUE, $5, $5)
                ON CONFLICT (email) DO NOTHING;
                """,
                [(u[0], u[1], u[2], u[3], now_utc) for u in staff_users],
            )
            await conn.executemany(
                "INSERT INTO user_roles (user_id, role_id) VALUES ($1, $2) ON CONFLICT DO NOTHING;",
                [(u[0], u[4]) for u in staff_users],
            )
            await conn.executemany(
                "INSERT INTO instructor_profiles (user_id, faculty, academic_title) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING;",
                [(u[0], u[5][0], u[5][1]) for u in staff_users if u[5] is not None],
            )

            # 2. Seed 1,000 Students across Grades 10 (333), 11 (333), 12 (334)
            grade_quotas = [(10, 333), (11, 333), (12, 334)]
            student_user_rows = []
            student_role_rows = []
            student_profile_rows = []
            students_by_grade: dict[int, list[tuple[uuid.UUID, str]]] = {10: [], 11: [], 12: []}

            for grade, count in grade_quotas:
                classes = CLASSES_BY_GRADE[grade]
                cohort = COHORT_BY_GRADE[grade]
                per_class_seq: dict[str, int] = {c: 0 for c in classes}
                for idx in range(count):
                    cls = classes[idx % len(classes)]
                    per_class_seq[cls] += 1
                    code = f"HS26-{cls}-{per_class_seq[cls]:03d}"
                    uid = uuid.uuid4()
                    email = f"{code.lower()}@hs.thpt.edu.vn"
                    full_name = _vietnamese_name(rng)
                    major = _major_for_class(cls)
                    student_user_rows.append((uid, email, student_pw_hash, full_name, True, now_utc, now_utc))
                    student_role_rows.append((uid, "student"))
                    student_profile_rows.append((uid, code, cohort, major, cls))
                    students_by_grade[grade].append((uid, code))

            await conn.executemany(
                """
                INSERT INTO users (user_id, email, password_hash, full_name, is_active, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                ON CONFLICT (email) DO NOTHING;
                """,
                student_user_rows,
            )
            await conn.executemany(
                "INSERT INTO user_roles (user_id, role_id) VALUES ($1, $2) ON CONFLICT DO NOTHING;",
                student_role_rows,
            )
            await conn.executemany(
                """
                INSERT INTO student_profiles (user_id, student_code, cohort, major, class_name)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (student_code) DO NOTHING;
                """,
                student_profile_rows,
            )

            # 3. Seed 20 Courses, 25 Course Versions (bộ sách GDPT 2018), 50 Modules, 100 Lessons, 50 Quizzes
            course_rows = []
            version_rows = []
            module_rows = []
            lesson_rows = []
            video_rows = []
            quiz_rows = []
            question_rows = []
            option_rows = []
            versions_by_grade: dict[int, list[tuple[str, str, list[tuple[str, str]]]]] = {10: [], 11: [], 12: []}

            quiz_counter = 0
            lesson_counter = 0
            for cid, cname, dept, grade, inst_idx, ver_list in COURSES_SPEC:
                course_rows.append((cid, cname, instructor_ids[inst_idx], dept, True, now_utc))
                for v_idx, (v_code, v_label) in enumerate(ver_list):
                    cv_id = f"{cid}-2026-{v_code}"
                    version_rows.append((cv_id, cid, v_label, date(2026, 9, 5), True, now_utc))

                    # 2 modules per version -> 4 lessons per version -> 25 * 4 = 100 lessons total
                    m1_id = f"MOD-{cv_id}-01"
                    m2_id = f"MOD-{cv_id}-02"
                    module_rows.append((m1_id, cv_id, f"Chương 1: Kiến thức nền tảng ({v_label})", 1))
                    module_rows.append((m2_id, cv_id, f"Chương 2: Vận dụng & Đánh giá ({v_label})", 2))

                    # 4 lessons: (video, quiz, reading, quiz) => 25*2 = 50 quizzes
                    l_specs = [
                        (m1_id, 1, "video", True, f"Bài giảng 1: Khái niệm trọng tâm {cname}"),
                        (m1_id, 2, "quiz", True, f"Kiểm tra thường xuyên: {cname}"),
                        (m2_id, 1, "reading", v_idx == 0, f"Chuyên đề đọc mở rộng: {cname}"),
                        (m2_id, 2, "quiz", True, f"Kiểm tra định kỳ / Ôn thi THPT: {cname}"),
                    ]
                    lesson_ids_for_cv: list[tuple[str, str]] = []
                    subj = _subject_key(cid)
                    q_stem, q_opts = QUESTION_TEMPLATES[subj]

                    for mod_id, l_ord, l_type, is_mand, l_title in l_specs:
                        lesson_counter += 1
                        lid = f"LES-{cv_id}-{lesson_counter:03d}"
                        lesson_rows.append((lid, mod_id, l_title, l_type, l_ord, is_mand))
                        lesson_ids_for_cv.append((lid, l_type))
                        if l_type == "video":
                            vid = f"VID-{cv_id}-{lesson_counter:03d}"
                            video_rows.append((vid, lid, 900, f"https://cdn.thpt.edu.vn/streams/{vid}.m3u8"))
                        elif l_type == "quiz":
                            quiz_counter += 1
                            qz_id = f"QZ-{cv_id}-{quiz_counter:03d}"
                            qz_kind = "Kiểm tra thường xuyên" if quiz_counter % 2 == 1 else "Kiểm tra cuối kỳ & Ôn thi THPT"
                            quiz_rows.append((qz_id, lid, f"{qz_kind} — {cname} ({v_label})", 30, 70, 3))
                            for q_ord in (1, 2):
                                q_id = f"Q-{qz_id}-{q_ord:02d}"
                                question_rows.append((q_id, qz_id, f"[Câu {q_ord}] {q_stem}", "single_choice", q_ord))
                                for o_ord, (o_text, is_corr) in enumerate(q_opts, start=1):
                                    opt_id = f"OPT-{q_id}-{o_ord}"
                                    option_rows.append((opt_id, q_id, o_text, is_corr, o_ord))

                    versions_by_grade[grade].append((cid, cv_id, lesson_ids_for_cv))

            await conn.executemany(
                "INSERT INTO courses (course_id, course_name, instructor_id, department, is_published, created_at) VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT DO NOTHING;",
                course_rows,
            )
            await conn.executemany(
                "INSERT INTO course_versions (course_version_id, course_id, version_label, effective_from, is_active, created_at) VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT DO NOTHING;",
                version_rows,
            )
            await conn.executemany(
                "INSERT INTO modules (module_id, course_version_id, title, order_index) VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING;",
                module_rows,
            )
            await conn.executemany(
                "INSERT INTO lessons (lesson_id, module_id, title, lesson_type, order_index, is_mandatory) VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT DO NOTHING;",
                lesson_rows,
            )
            await conn.executemany(
                "INSERT INTO video_assets (video_id, lesson_id, duration_seconds, stream_url) VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING;",
                video_rows,
            )
            await conn.executemany(
                "INSERT INTO quizzes (quiz_id, lesson_id, title, time_limit_minutes, pass_percentage, max_attempts) VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT DO NOTHING;",
                quiz_rows,
            )
            await conn.executemany(
                "INSERT INTO questions (question_id, quiz_id, content, question_type, order_index) VALUES ($1, $2, $3, $4, $5) ON CONFLICT DO NOTHING;",
                question_rows,
            )
            await conn.executemany(
                "INSERT INTO question_options (option_id, question_id, content, is_correct, order_index) VALUES ($1, $2, $3, $4, $5) ON CONFLICT DO NOTHING;",
                option_rows,
            )

            # 4. Seed Grade-aligned Enrollments (1st active version per course for each student)
            enrollment_rows = []
            telemetry_rows = []
            enr_seq = 0
            for grade, stu_list in students_by_grade.items():
                seen_courses: dict[str, tuple[str, list[tuple[str, str]]]] = {}
                for cid, cv_id, l_list in versions_by_grade[grade]:
                    if cid not in seen_courses:
                        seen_courses[cid] = (cv_id, l_list)
                for s_idx, (uid, s_code) in enumerate(stu_list):
                    for cid, (cv_id, l_list) in seen_courses.items():
                        enr_seq += 1
                        enr_id = f"ENR-2026-{enr_seq:05d}"
                        enr_time = now_utc - timedelta(days=14)
                        enrollment_rows.append((enr_id, uid, cid, cv_id, enr_time, "active"))

                        # Seed initial Outbox telemetry_events for first 30 students
                        if s_idx < 10 and l_list:
                            first_lid, _ = l_list[0]
                            ev_ts = now_utc - timedelta(days=2)
                            telemetry_rows.append((
                                f"evt-{uuid.uuid4()}",
                                "lesson_opened",
                                enr_id,
                                s_code,
                                cid,
                                cv_id,
                                first_lid,
                                "1.0.0",
                                json.dumps({"device": "desktop", "referrer": "course_outline"}),
                                ev_ts,
                                now_utc,
                                False,
                            ))

            await conn.executemany(
                """
                INSERT INTO enrollments (enrollment_id, student_id, course_id, course_version_id, enrolled_at, status)
                VALUES ($1, $2, $3, $4, $5, $6)
                ON CONFLICT DO NOTHING;
                """,
                enrollment_rows,
            )
            await conn.executemany(
                """
                INSERT INTO telemetry_events (
                    event_id, event_type, enrollment_id, student_id, course_id, course_version_id,
                    lesson_id, schema_version, payload, event_timestamp, created_at, is_exported
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9::jsonb, $10, $11, $12)
                ON CONFLICT DO NOTHING;
                """,
                telemetry_rows,
            )

        # Seed grade 10-12 Question Bank, Mock Exams, and Interactive Video Checkpoints
        from database.seeds.seed_exam_2025 import seed_exam_2025_asyncpg

        exam_stats = await seed_exam_2025_asyncpg(conn)

        return {
            "students": len(student_profile_rows),
            "instructors": len(instructor_ids),
            "courses": len(course_rows),
            "course_versions": len(version_rows),
            "modules": len(module_rows),
            "lessons": len(lesson_rows),
            "quizzes": len(quiz_rows),
            "questions": len(question_rows),
            "enrollments": len(enrollment_rows),
            "telemetry_events": len(telemetry_rows),
            **exam_stats,
        }
    finally:
        await conn.close()


if __name__ == "__main__":
    stats = asyncio.run(seed_all())
    print(f"Seed complete: {stats}")
