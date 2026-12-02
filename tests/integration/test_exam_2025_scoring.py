"""Unit and dataset tests for 2025 GDPT 2018 Question Bank validation and Progressive Scoring Engine (Task 2)."""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "apps" / "lms-api"))
sys.path.insert(0, str(ROOT_DIR))

from app.services.exam_scoring_2025 import (  # noqa: E402
    PART2_PROGRESSIVE_POINTS,
    grade_mock_exam,
    normalize_short_answer,
    score_question_2025,
    validate_question_payload,
)
from database.seeds.seed_exam_2025 import build_seed_dataset  # noqa: E402


def test_validate_question_payload_enforces_three_formats() -> None:
    # Valid multiple choice
    validate_question_payload(
        "multiple_choice",
        {"options": [{"key": k, "text": f"Opt {k}"} for k in ("A", "B", "C", "D")]},
        {"correct_key": "B"},
    )
    # Invalid option count
    with pytest.raises(ValueError, match="4 phương án"):
        validate_question_payload(
            "multiple_choice",
            {"options": [{"key": "A", "text": "Only 1"}]},
            {"correct_key": "A"},
        )

    # Valid true_false_4
    validate_question_payload(
        "true_false_4",
        {"statements": [{"key": k, "text": f"Ý {k}"} for k in ("a", "b", "c", "d")]},
        {"statements": {"a": True, "b": False, "c": True, "d": False}},
    )
    # Missing statement d
    with pytest.raises(ValueError, match="a, b, c, d"):
        validate_question_payload(
            "true_false_4",
            {"statements": [{"key": k, "text": f"Ý {k}"} for k in ("a", "b", "c")]},
            {"statements": {"a": True, "b": False, "c": True}},
        )

    # Valid short_answer up to 4 chars (e.g. "-2,5" -> 4 chars)
    validate_question_payload(
        "short_answer",
        {"unit": "cm", "max_length": 4},
        {"accepted_values": ["-2,5", "-2.5"], "numeric_tolerance": 0.0},
    )
    # Over 4 non-space characters rejected per OMR 2025 specification
    with pytest.raises(ValueError, match="tối đa 4 ký tự"):
        validate_question_payload(
            "short_answer",
            {"unit": ""},
            {"accepted_values": ["12345"]},
        )


def test_score_part2_progressive_lookup() -> None:
    q_meta = {"statements": [{"key": k, "text": k} for k in ("a", "b", "c", "d")]}
    q_key = {"statements": {"a": True, "b": False, "c": True, "d": False}}

    cases = [
        ({"a": False, "b": True, "c": False, "d": True}, Decimal("0.00"), False),
        ({"a": True, "b": True, "c": False, "d": True}, Decimal("0.10"), False),
        ({"a": True, "b": False, "c": False, "d": True}, Decimal("0.25"), False),
        ({"a": True, "b": False, "c": True, "d": True}, Decimal("0.50"), False),
        ({"a": True, "b": False, "c": True, "d": False}, Decimal("1.00"), True),
    ]
    for idx, (student_ans, expected_pts, expected_full) in enumerate(cases):
        res = score_question_2025(
            question_format="true_false_4",
            metadata=q_meta,
            answer_key=q_key,
            submitted_answer=student_ans,
            weight=Decimal("1.00"),
        )
        assert res["score"] == expected_pts, f"Case {idx} score mismatch"
        assert res["is_correct"] is expected_full
        assert PART2_PROGRESSIVE_POINTS[idx] == expected_pts


def test_score_part3_short_answer_comma_dot_and_weights() -> None:
    assert normalize_short_answer(" -2,5 ") == "-2.5"
    meta = {"unit": "cm"}
    key = {"accepted_values": ["-2,5", "-2.5"], "numeric_tolerance": 0.0}

    # Toán weight = 0.50
    res_math = score_question_2025("short_answer", meta, key, "-2.5", weight=Decimal("0.50"))
    assert res_math["score"] == Decimal("0.50")
    assert res_math["is_correct"] is True

    # Lý/Hóa/Sinh weight = 0.25
    res_phys = score_question_2025("short_answer", meta, key, " -2,5 ", weight=Decimal("0.25"))
    assert res_phys["score"] == Decimal("0.25")
    assert res_phys["is_correct"] is True

    # Wrong answer -> 0.00
    res_wrong = score_question_2025("short_answer", meta, key, "2.5", weight=Decimal("0.50"))
    assert res_wrong["score"] == Decimal("0.00")
    assert res_wrong["is_correct"] is False


def test_grade_all_seeded_templates_grades_10_11_12() -> None:
    """Verify every seeded exam across grades 10, 11, 12 sums cleanly to 10.00 when answered perfectly."""
    all_courses = {
        "TOAN10": {"course_name": "Toán 10", "instructor_id": None},
        "ANH10": {"course_name": "Tiếng Anh 10", "instructor_id": None},
        "SU10": {"course_name": "Lịch sử 10", "instructor_id": None},
        "TOAN11": {"course_name": "Toán 11", "instructor_id": None},
        "LY11": {"course_name": "Vật lý 11", "instructor_id": None},
        "HOA11": {"course_name": "Hóa 11", "instructor_id": None},
        "TIN11": {"course_name": "Tin 11", "instructor_id": None},
        "GDKTPL11": {"course_name": "GDKT&PL 11", "instructor_id": None},
        "ANH11": {"course_name": "Tiếng Anh 11", "instructor_id": None},
        "SU11": {"course_name": "Lịch sử 11", "instructor_id": None},
        "TOAN12": {"course_name": "Toán 12", "instructor_id": None},
        "LY12": {"course_name": "Vật lý 12", "instructor_id": None},
        "HOA12": {"course_name": "Hóa 12", "instructor_id": None},
        "SINH12": {"course_name": "Sinh 12", "instructor_id": None},
        "SU12": {"course_name": "Lịch sử 12", "instructor_id": None},
        "TIN12": {"course_name": "Tin học 12", "instructor_id": None},
        "ANH12": {"course_name": "Tiếng Anh 12", "instructor_id": None},
    }
    videos = {cid: f"VID-{cid}-01" for cid in all_courses}
    dataset = build_seed_dataset(all_courses, videos)

    q_lookup = {q["question_id"]: q for q in dataset["bank_questions"]}
    tpl_questions: dict[str, list[dict]] = {}
    for mq in dataset["mock_exam_questions"]:
        tpl_questions.setdefault(mq["exam_id"], []).append(mq)

    # Every seeded video got checkpoints (across grades 10, 11, 12)
    assert len(dataset["video_checkpoints"]) >= len(all_courses) * 2

    # Spot check we seeded midterm, semester, AND thpt_qg_2025 templates
    exam_types = {t["exam_type"] for t in dataset["mock_exam_templates"]}
    grades = {t["grade_level"] for t in dataset["mock_exam_templates"]}
    assert exam_types == {"midterm", "semester", "thpt_qg_2025"}
    assert grades == {"10", "11", "12"}
    assert all(t["grade_level"] == "12" for t in dataset["mock_exam_templates"] if t["exam_type"] == "thpt_qg_2025")

    for tpl in dataset["mock_exam_templates"]:
        ex_id = tpl["exam_id"]
        items = []
        perfect_answers = {}
        for mq in tpl_questions[ex_id]:
            q = q_lookup[mq["question_id"]]
            items.append({
                "question_id": q["question_id"],
                "part_number": mq["part_number"],
                "points_weight": mq["points_weight"],
                "track_tag": mq["track_tag"],
                "question_format": q["question_format"],
                "metadata_json": q["metadata_json"],
                "answer_key_json": q["answer_key_json"],
            })
            if q["question_format"] == "multiple_choice":
                perfect_answers[q["question_id"]] = q["answer_key_json"]["correct_key"]
            elif q["question_format"] == "true_false_4":
                perfect_answers[q["question_id"]] = q["answer_key_json"]["statements"]
            else:
                perfect_answers[q["question_id"]] = q["answer_key_json"]["accepted_values"][0]

        if ex_id == "EX-TIN12-THPT2025-01":
            with pytest.raises(ValueError, match="phân ban"):
                grade_mock_exam(items, perfect_answers, selected_track=None)
            graded = grade_mock_exam(items, perfect_answers, selected_track="cs_track")
            assert graded["max_score"] == Decimal("10.00")
            assert graded["total_score"] == Decimal("10.00")
            # Applied-track questions should be excluded when cs_track is selected
            assert len(graded["per_question"]) == 28  # 24 + 2 common + 2 cs_track
        else:
            graded = grade_mock_exam(items, perfect_answers, selected_track=None)
            assert graded["max_score"] == Decimal("10.00"), f"{ex_id} max_score != 10.00"
            assert graded["total_score"] == Decimal("10.00"), f"{ex_id} total_score != 10.00"


def test_grade_partial_math_exam_exact_decimal() -> None:
    """Verify mixed scoring on Toán 2025 (12 P.I + 4 P.II + 6 P.III): 2.50 + 1.85 + 2.00 = 6.35."""
    items = []
    answers = {}
    for i in range(12):
        qid = f"M-P1-{i}"
        items.append({
            "question_id": qid,
            "part_number": 1,
            "points_weight": Decimal("0.25"),
            "track_tag": "common",
            "question_format": "multiple_choice",
            "metadata_json": {"options": [{"key": k, "text": k} for k in ("A", "B", "C", "D")]},
            "answer_key_json": {"correct_key": "A"},
        })
        answers[qid] = "A" if i < 10 else "B"  # 10 * 0.25 = 2.50

    p2_hits = [4, 3, 2, 1]  # 1.00 + 0.50 + 0.25 + 0.10 = 1.85
    for idx, hits in enumerate(p2_hits):
        qid = f"M-P2-{idx}"
        keys = ("a", "b", "c", "d")
        items.append({
            "question_id": qid,
            "part_number": 2,
            "points_weight": Decimal("1.00"),
            "track_tag": "common",
            "question_format": "true_false_4",
            "metadata_json": {"statements": [{"key": k, "text": k} for k in keys]},
            "answer_key_json": {"statements": {k: True for k in keys}},
        })
        answers[qid] = {k: (j < hits) for j, k in enumerate(keys)}

    for i in range(6):
        qid = f"M-P3-{i}"
        items.append({
            "question_id": qid,
            "part_number": 3,
            "points_weight": Decimal("0.50"),
            "track_tag": "common",
            "question_format": "short_answer",
            "metadata_json": {"unit": ""},
            "answer_key_json": {"accepted_values": ["3,5", "3.5"], "numeric_tolerance": 0.0},
        })
        answers[qid] = "3.5" if i < 4 else "9.9"  # 4 * 0.50 = 2.00

    res = grade_mock_exam(items, answers)
    assert res["part_scores"]["1"] == Decimal("2.50")
    assert res["part_scores"]["2"] == Decimal("1.85")
    assert res["part_scores"]["3"] == Decimal("2.00")
    assert res["total_score"] == Decimal("6.35")
