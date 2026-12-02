"""Word (.docx) and PDF (.pdf) multi-format Vietnamese exam & practice question parser."""

from __future__ import annotations

import io
import re
from typing import Any

import docx
from pypdf import PdfReader

from app.services.exam_scoring_2025 import normalize_short_answer, validate_question_payload

MAX_UPLOAD_BYTES = 10 * 1024 * 1024

QUESTION_START_RE = re.compile(
    r"^(?:Câu|Cau|Question)\s+(\d+)\s*(?:\[([^\]]+)\])?\s*[:.)-]?\s*(.*)$",
    re.IGNORECASE,
)
PART_HEADER_RE = re.compile(r"^(?:PHẦN|PHAN|PART)\s+(I|II|III|1|2|3)\b", re.IGNORECASE)
ANSWER_KEY_TABLE_RE = re.compile(r"^(?:BẢNG\s*ĐÁP\s*ÁN|BANG\s*DAP\s*AN)\b", re.IGNORECASE)
EXPLANATION_RE = re.compile(
    r"^(?:Lời\s*giải|Loi\s*giai|Giải\s*thích|Giai\s*thich|Hướng\s*dẫn|Huong\s*dan)\s*[:.]\s*(.*)$",
    re.IGNORECASE,
)
ANSWER_LINE_RE = re.compile(
    r"^(?:Đáp\s*án(?:\s*đúng)?|Dap\s*an(?:\s*dung)?|Answer)\s*[:.]\s*(.*)$",
    re.IGNORECASE,
)
OPTION_TOKEN_RE = re.compile(r"(?:^|\s)([A-D])[.)]\s+", re.MULTILINE)
TF_LINE_RE = re.compile(r"^([a-d])[.)]\s*(.+)$")

DIFFICULTY_MAP = {
    "nhan biet": "recognition",
    "nhận biết": "recognition",
    "recognition": "recognition",
    "thong hieu": "comprehension",
    "thông hiểu": "comprehension",
    "thong dung": "comprehension",
    "thông dụng": "comprehension",
    "comprehension": "comprehension",
    "van dung cao": "high_application",
    "vận dụng cao": "high_application",
    "high_application": "high_application",
    "vdc": "high_application",
    "van dung": "application",
    "vận dụng": "application",
    "application": "application",
}


def extract_text_from_document(filename: str, raw_bytes: bytes) -> str:
    """Extract normalized plain-text lines from a .docx Word or .pdf file."""
    if not raw_bytes:
        raise ValueError("Tệp tải lên đang trống.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("Kích thước tệp vượt quá giới hạn tối đa 10MB.")

    lower_name = (filename or "").strip().lower()
    if lower_name.endswith(".docx"):
        try:
            doc = docx.Document(io.BytesIO(raw_bytes))
        except Exception as exc:
            raise ValueError("Không thể đọc tệp Word (.docx). Vui lòng kiểm tra lại định dạng tệp.") from exc
        lines: list[str] = []
        for para in doc.paragraphs:
            txt = para.text.strip()
            if txt:
                lines.append(txt)
        for tbl in doc.tables:
            for row in tbl.rows:
                row_txt = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_txt:
                    lines.append(row_txt)
        return "\n".join(lines)

    if lower_name.endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
        except Exception as exc:
            raise ValueError("Không thể đọc tệp PDF (.pdf). Vui lòng kiểm tra lại tệp.") from exc
        page_texts: list[str] = []
        for page in reader.pages:
            txt = (page.extract_text() or "").strip()
            if txt:
                page_texts.append(txt)
        return "\n".join(page_texts)

    raise ValueError("Định dạng không được hỗ trợ. Vui lòng chọn tệp Word (.docx) hoặc PDF (.pdf).")


def _map_difficulty(tag: str | None) -> str:
    if not tag:
        return "recognition"
    cleaned = tag.strip().lower()
    for key, val in DIFFICULTY_MAP.items():
        if key in cleaned:
            return val
    return "recognition"


def _parse_trailing_answer_table(lines: list[str]) -> dict[str, str]:
    joined = " ".join(lines)
    pairs = re.findall(r"(\d+)\s*[.:-]?\s*([A-D])\b", joined, flags=re.IGNORECASE)
    return {num: ans.upper() for num, ans in pairs}


def _parse_tf_answer(ans_raw: str) -> dict[str, bool] | None:
    explicit = re.findall(
        r"([a-dA-D])\s*[-:.)]?\s*(Đúng|Dung|Sai|True|False|Đ|D|S|T|F)\b",
        ans_raw,
        flags=re.IGNORECASE,
    )
    if len(explicit) == 4:
        out: dict[str, bool] = {}
        for k, v in explicit:
            val_l = v.strip().lower()
            out[k.lower()] = val_l in ("đúng", "dung", "true", "đ", "d", "t")
        if set(out.keys()) == {"a", "b", "c", "d"}:
            return out

    tokens = re.findall(r"\b(Đúng|Dung|Sai|True|False|Đ|S|T|F)\b", ans_raw, flags=re.IGNORECASE)
    if len(tokens) == 4:
        return {
            k: tok.strip().lower() in ("đúng", "dung", "true", "đ", "t")
            for k, tok in zip(("a", "b", "c", "d"), tokens)
        }
    return None


def _split_inline_options(block_text: str) -> tuple[dict[str, str], int]:
    matches = list(OPTION_TOKEN_RE.finditer(block_text))
    if len(matches) < 4:
        return {}, -1
    ordered: dict[str, str] = {}
    first_pos = -1
    keys_seen = [m.group(1) for m in matches]
    for start_idx in range(len(matches) - 3):
        if keys_seen[start_idx : start_idx + 4] == ["A", "B", "C", "D"]:
            slice_m = matches[start_idx : start_idx + 4]
            first_pos = slice_m[0].start()
            for i, m in enumerate(slice_m):
                end_pos = slice_m[i + 1].start() if i + 1 < 4 else len(block_text)
                ordered[m.group(1)] = block_text[m.end() : end_pos].strip()
            break
    return ordered, first_pos


def parse_vietnamese_questions(raw_text: str, default_topic: str = "Chuyên đề GDPT 2018") -> dict[str, Any]:
    """Parse multi-format Vietnamese questions (Parts I, II, III) from plain text."""
    raw_lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]

    # Separate optional trailing Bảng đáp án
    main_lines: list[str] = []
    answer_table_lines: list[str] = []
    in_ans_table = False
    for ln in raw_lines:
        if ANSWER_KEY_TABLE_RE.match(ln):
            in_ans_table = True
            continue
        if in_ans_table:
            answer_table_lines.append(ln)
        else:
            main_lines.append(ln)

    trailing_key_map = _parse_trailing_answer_table(answer_table_lines)

    blocks: list[tuple[str, str | None, list[str]]] = []
    cur_num: str | None = None
    cur_tag: str | None = None
    cur_lines: list[str] = []

    for ln in main_lines:
        if PART_HEADER_RE.match(ln):
            continue
        m_q = QUESTION_START_RE.match(ln)
        if m_q:
            if cur_num is not None:
                blocks.append((cur_num, cur_tag, cur_lines))
            cur_num = m_q.group(1)
            cur_tag = m_q.group(2)
            first_rest = m_q.group(3).strip()
            cur_lines = [first_rest] if first_rest else []
        elif cur_num is not None:
            cur_lines.append(ln)

    if cur_num is not None:
        blocks.append((cur_num, cur_tag, cur_lines))

    questions: list[dict[str, Any]] = []
    warnings: list[str] = []

    for q_num, q_tag, b_lines in blocks:
        difficulty = _map_difficulty(q_tag)
        answer_raw = ""
        explanation_parts: list[str] = []
        body_lines: list[str] = []
        mode_tail: str | None = None

        for ln in b_lines:
            m_ans = ANSWER_LINE_RE.match(ln)
            if m_ans:
                answer_raw = m_ans.group(1).strip()
                mode_tail = "ans"
                continue
            m_exp = EXPLANATION_RE.match(ln)
            if m_exp:
                if m_exp.group(1).strip():
                    explanation_parts.append(m_exp.group(1).strip())
                mode_tail = "exp"
                continue
            if mode_tail == "exp":
                explanation_parts.append(ln)
            else:
                body_lines.append(ln)

        if not answer_raw and q_num in trailing_key_map:
            answer_raw = trailing_key_map[q_num]

        explanation = " ".join(explanation_parts).strip() or "Theo hướng dẫn đáp án chuẩn GDPT 2018."

        # 1. Check Part II (a, b, c, d statements)
        tf_stmts: dict[str, str] = {}
        stem_lines_tf: list[str] = []
        for ln in body_lines:
            m_tf = TF_LINE_RE.match(ln)
            if m_tf:
                tf_stmts[m_tf.group(1).lower()] = m_tf.group(2).strip()
            elif not tf_stmts:
                stem_lines_tf.append(ln)

        if set(tf_stmts.keys()) == {"a", "b", "c", "d"}:
            tf_key = _parse_tf_answer(answer_raw)
            if tf_key is None:
                warnings.append(f"Câu {q_num}: Thiếu đáp án 4 ý a-b-c-d hợp lệ (VD: Đáp án: a-Đ, b-S, c-Đ, d-S).")
                continue
            stem = " ".join(stem_lines_tf).strip()
            meta = {"statements": [{"key": k, "text": tf_stmts[k]} for k in ("a", "b", "c", "d")]}
            key_json = {"statements": tf_key}
            fmt = "true_false_4"
        else:
            joined_body = "\n".join(body_lines)
            mc_opts, first_opt_pos = _split_inline_options(joined_body)
            if len(mc_opts) == 4:
                stem = joined_body[:first_opt_pos].strip() if first_opt_pos > 0 else joined_body.strip()
                m_letter = re.search(r"([A-D])", answer_raw.upper())
                if not m_letter:
                    warnings.append(f"Câu {q_num}: Thiếu đáp án đúng A/B/C/D.")
                    continue
                meta = {"options": [{"key": k, "text": mc_opts[k]} for k in ("A", "B", "C", "D")]}
                key_json = {"correct_key": m_letter.group(1)}
                fmt = "multiple_choice"
            else:
                stem = " ".join(body_lines).strip()
                norm_sa = normalize_short_answer(answer_raw)
                if not norm_sa:
                    warnings.append(f"Câu {q_num}: Không nhận diện được lựa chọn A-D hay đáp án trả lời ngắn.")
                    continue
                comma_variant = norm_sa.replace(".", ",")
                raw_clean = answer_raw.strip().replace(" ", "")
                accepted = list(dict.fromkeys([raw_clean, comma_variant, norm_sa]))
                meta = {"unit": "", "max_length": 4, "placeholder": "VD: 12,5"}
                key_json = {"accepted_values": accepted, "numeric_tolerance": 0.0}
                fmt = "short_answer"

        try:
            validate_question_payload(fmt, meta, key_json)
        except ValueError as exc:
            warnings.append(f"Câu {q_num}: {exc}")
            continue

        questions.append({
            "topic": default_topic,
            "difficulty": difficulty,
            "question_format": fmt,
            "track_tag": "common",
            "stem": stem,
            "metadata_json": meta,
            "answer_key_json": key_json,
            "explanation": explanation,
        })

    if not questions and not warnings:
        warnings.append("Không tìm thấy câu hỏi nào có đánh số dạng 'Câu 1: ...' trong tệp tải lên.")

    return {"questions": questions, "warnings": warnings}
