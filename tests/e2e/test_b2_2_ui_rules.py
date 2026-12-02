"""Static UI compliance & design-system audit for apps/analytics-web (5 Dashboard Screens)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]


def test_analytics_web_anti_ai_slop_and_required_screens() -> None:
    web_src = ROOT_DIR / "apps" / "analytics-web" / "src"
    files = list(web_src.rglob("*.ts")) + list(web_src.rglob("*.tsx")) + list(web_src.rglob("*.css"))
    assert len(files) >= 10

    emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
    forbidden = [
        "bg-gradient-",
        "from-purple",
        "to-purple",
        "from-indigo",
        "from-violet",
        "rounded-2xl",
        "rounded-3xl",
        "shadow-lg",
        "shadow-xl",
        "shadow-2xl",
        "dark:",
    ]

    for f in files:
        content = f.read_text(encoding="utf-8")
        assert not emoji_re.search(content), f"Emoji found in {f}"
        for pat in forbidden:
            assert pat not in content, f"Forbidden Anti-AI-Slop token '{pat}' in {f}"

    # Verify all 5 screens + watermark + rules exist
    for screen in ("overview", "courses", "videos", "questions", "ops"):
        assert (web_src / "app" / screen / "page.tsx").exists()

    shell = (web_src / "components" / "layout" / "analytics-shell.tsx").read_text(encoding="utf-8")
    assert "Cửa sổ đối soát 7 ngày" in shell
    assert "Chốt an toàn" in shell
    assert "Chờ backfill" in shell
    assert "strokeWidth={1.5}" in shell

    questions_page = (web_src / "app" / "questions" / "page.tsx").read_text(encoding="utf-8")
    assert "Cỡ mẫu nhỏ" in questions_page
    assert "Tổng lượt trả lời" in questions_page
    assert "Số học sinh trả lời" in questions_page

    ops_page = (web_src / "app" / "ops" / "page.tsx").read_text(encoding="utf-8")
    assert "Phương trình Cân bằng Dữ liệu" in ops_page
    assert "batch_manifest" in ops_page
    assert "Checkpoint" in ops_page
    assert "/ops/backfill-pending" in ops_page
    assert "/ops/backfill/approve" in ops_page
