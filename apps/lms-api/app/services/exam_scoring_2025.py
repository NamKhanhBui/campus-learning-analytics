"""GDPT 2018 & Quyet dinh 764/QD-BGDDT progressive validation and scoring service."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

PART1_KEYS = ("A", "B", "C", "D")
PART2_KEYS = ("a", "b", "c", "d")
PART2_PROGRESSIVE_POINTS: dict[int, Decimal] = {
    0: Decimal("0.00"),
    1: Decimal("0.10"),
    2: Decimal("0.25"),
    3: Decimal("0.50"),
    4: Decimal("1.00"),
}
SHORT_ANSWER_REGEX = re.compile(r"^-?[0-9]+(\.[0-9]+)?$")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def normalize_short_answer(raw: Any) -> str:
    """Normalize student or author short-answer text (trim whitespace, ',' -> '.')."""
    if isinstance(raw, dict):
        raw = raw.get("value", raw.get("text", ""))
    if raw is None:
        return ""
    cleaned = re.sub(r"\s+", "", str(raw)).replace(",", ".")
    return cleaned


def validate_question_payload(
    question_format: str,
    metadata: dict[str, Any],
    answer_key: dict[str, Any],
) -> None:
    """Validate structure & answer keys for all 3 GDPT 2018 question formats."""
    if question_format == "multiple_choice":
        options = metadata.get("options")
        if not isinstance(options, list) or len(options) != 4:
            raise ValueError("Câu trắc nghiệm Phần I phải có đủ 4 phương án A, B, C, D.")
        opt_keys = {str(o.get("key", "")).upper() for o in options if isinstance(o, dict)}
        if opt_keys != set(PART1_KEYS):
            raise ValueError("Câu trắc nghiệm Phần I phải có đủ 4 phương án A, B, C, D.")
        correct = str(answer_key.get("correct_key", "")).upper()
        if correct not in PART1_KEYS:
            raise ValueError("Đáp án đúng Phần I phải thuộc tập {A, B, C, D}.")
        return

    if question_format == "true_false_4":
        stmts = metadata.get("statements")
        if not isinstance(stmts, list) or len(stmts) != 4:
            raise ValueError("Câu Đúng/Sai phải có đủ 4 ý a, b, c, d.")
        stmt_keys = {str(s.get("key", "")).lower() for s in stmts if isinstance(s, dict)}
        key_map = answer_key.get("statements")
        if stmt_keys != set(PART2_KEYS) or not isinstance(key_map, dict) or set(key_map.keys()) != set(PART2_KEYS):
            raise ValueError("Câu Đúng/Sai phải có đủ 4 ý a, b, c, d.")
        if any(not isinstance(v, bool) for v in key_map.values()):
            raise ValueError("Giá trị đáp án cho 4 ý a, b, c, d phải là kiểu boolean (true/false).")
        return

    if question_format == "short_answer":
        accepted = answer_key.get("accepted_values")
        if not isinstance(accepted, list) or not accepted:
            raise ValueError("Câu trả lời ngắn Phần III phải có ít nhất một giá trị đáp án hợp lệ.")
        for val in accepted:
            norm = normalize_short_answer(val)
            if not norm or len(norm) > 4:
                raise ValueError("Đáp án trả lời ngắn tối đa 4 ký tự theo quy chuẩn phiếu tô 2025.")
            if not SHORT_ANSWER_REGEX.match(norm):
                raise ValueError("Đáp án trả lời ngắn chỉ gồm chữ số, dấu trừ '-' và dấu thập phân '.' hoặc ','.")
        return

    raise ValueError(f"Định dạng câu hỏi không được hỗ trợ: {question_format}")


def _extract_submitted_mc(submitted: Any) -> str:
    if isinstance(submitted, dict):
        submitted = submitted.get("key", submitted.get("selected", ""))
    return str(submitted or "").strip().upper()


def _extract_submitted_tf(submitted: Any) -> dict[str, Any]:
    if isinstance(submitted, dict) and isinstance(submitted.get("statements"), dict):
        return submitted["statements"]
    return submitted if isinstance(submitted, dict) else {}


def score_question_2025(
    question_format: str,
    metadata: dict[str, Any],
    answer_key: dict[str, Any],
    submitted_answer: Any,
    weight: Decimal = Decimal("1.00"),
) -> dict[str, Any]:
    """Score a single 2025-format question and return score, max_score, and correctness detail."""
    del metadata  # preserved cleanly in signature for callers & future format extensions
    w = Decimal(str(weight))

    if question_format == "multiple_choice":
        correct_key = str(answer_key.get("correct_key", "")).upper()
        chosen = _extract_submitted_mc(submitted_answer)
        is_corr = bool(chosen) and chosen == correct_key
        return {
            "score": _q2(w if is_corr else Decimal("0.00")),
            "max_score": _q2(w),
            "is_correct": is_corr,
            "hits": 1 if is_corr else 0,
            "correct_answer": correct_key,
        }

    if question_format == "true_false_4":
        expected_map = answer_key.get("statements", {})
        student_map = _extract_submitted_tf(submitted_answer)
        hits = 0
        for k in PART2_KEYS:
            if k in student_map and isinstance(student_map[k], bool) and student_map[k] is expected_map.get(k):
                hits += 1
        pts = _q2(PART2_PROGRESSIVE_POINTS[hits] * w)
        return {
            "score": pts,
            "max_score": _q2(w),
            "is_correct": hits == 4,
            "hits": hits,
            "correct_answer": expected_map,
        }

    if question_format == "short_answer":
        accepted = answer_key.get("accepted_values", [])
        tol_raw = answer_key.get("numeric_tolerance", 0.0)
        tol = Decimal(str(tol_raw or 0))
        norm_sub = normalize_short_answer(submitted_answer)
        is_corr = False

        if norm_sub and len(norm_sub) <= 4:
            norm_accepted = {normalize_short_answer(v) for v in accepted}
            if norm_sub in norm_accepted:
                is_corr = True
            elif tol > Decimal("0") and SHORT_ANSWER_REGEX.match(norm_sub):
                try:
                    sub_dec = Decimal(norm_sub)
                    for acc in norm_accepted:
                        if abs(sub_dec - Decimal(acc)) <= tol:
                            is_corr = True
                            break
                except InvalidOperation:
                    is_corr = False

        return {
            "score": _q2(w if is_corr else Decimal("0.00")),
            "max_score": _q2(w),
            "is_correct": is_corr,
            "hits": 1 if is_corr else 0,
            "correct_answer": accepted[0] if accepted else "",
        }

    raise ValueError(f"Định dạng câu hỏi không được hỗ trợ: {question_format}")


def grade_mock_exam(
    items: list[dict[str, Any]],
    answers: dict[str, Any],
    selected_track: str | None = None,
) -> dict[str, Any]:
    """Grade an entire exam template (Midterm, Semester, or THPT QG 2025) server-side."""
    has_track_options = any(str(it.get("track_tag", "common")) != "common" for it in items)
    if has_track_options and selected_track not in ("cs_track", "applied_track"):
        raise ValueError("Thí sinh phải chọn phân ban (cs_track hoặc applied_track) cho đề Tin học.")

    part_scores: dict[str, Decimal] = {"1": Decimal("0.00"), "2": Decimal("0.00"), "3": Decimal("0.00")}
    total_score = Decimal("0.00")
    max_score = Decimal("0.00")
    per_question: list[dict[str, Any]] = []

    for item in items:
        track = str(item.get("track_tag", "common"))
        if track != "common" and track != selected_track:
            continue

        qid = item["question_id"]
        part_str = str(item["part_number"])
        weight = Decimal(str(item["points_weight"]))
        sub_ans = answers.get(qid)

        graded = score_question_2025(
            question_format=item["question_format"],
            metadata=item.get("metadata_json") or {},
            answer_key=item.get("answer_key_json") or {},
            submitted_answer=sub_ans,
            weight=weight,
        )

        part_scores[part_str] = _q2(part_scores.get(part_str, Decimal("0.00")) + graded["score"])
        total_score = _q2(total_score + graded["score"])
        max_score = _q2(max_score + graded["max_score"])
        per_question.append({
            "question_id": qid,
            "part_number": int(part_str),
            "submitted_answer": sub_ans,
            "score": float(graded["score"]),
            "max_score": float(graded["max_score"]),
            "is_correct": graded["is_correct"],
            "hits": graded["hits"],
            "correct_answer": graded["correct_answer"],
            "explanation": item.get("explanation", ""),
        })

    return {
        "total_score": total_score,
        "max_score": max_score,
        "part_scores": part_scores,
        "per_question": per_question,
    }
