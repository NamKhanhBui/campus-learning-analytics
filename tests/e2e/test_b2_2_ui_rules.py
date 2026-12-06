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

    # Mobile, design-token parity & typography unification checks across analytics-web
    globals_css = (web_src / "app" / "globals.css").read_text(encoding="utf-8")
    lms_globals_css = (ROOT_DIR / "apps" / "lms-web" / "src" / "app" / "globals.css").read_text(encoding="utf-8")
    assert "overflow-x: clip;" in globals_css
    assert "scroll-padding-top:" in globals_css
    assert "prefers-reduced-motion: reduce" in globals_css

    def _extract_root_tokens(css_text: str) -> dict[str, str]:
        match = re.search(r":root\s*\{([^}]+)\}", css_text, re.S)
        assert match is not None, "Missing :root block"
        tokens: dict[str, str] = {}
        for raw_line in match.group(1).splitlines():
            line = raw_line.strip()
            if line.startswith("--") and ":" in line:
                key, val = line.split(":", 1)
                tokens[key.strip()] = val.rstrip(";").strip().lower()
        return tokens

    ana_tokens = _extract_root_tokens(globals_css)
    lms_tokens = _extract_root_tokens(lms_globals_css)
    assert ana_tokens == lms_tokens, "CSS :root tokens drifted between lms-web and analytics-web"
    assert ana_tokens["--color-accent"] == "#1e3a8a"
    assert ana_tokens["--color-success"] == "#047857"
    assert ana_tokens["--color-success-bg"] == "#ecfdf5"
    assert ana_tokens["--color-success-border"] == "#a7f3d0"
    assert ana_tokens["--color-danger"] == "#b91c1c"
    assert (ROOT_DIR / "design.md").exists()
    assert (ROOT_DIR / "UI_PROGRESS.md").exists()

    for f in files:
        lower_txt = f.read_text(encoding="utf-8").lower()
        for off_green in ("#15803d", "#f0fdf4", "#bbf7d0", "#065f46"):
            assert off_green not in lower_txt, f"Off-token green '{off_green}' in {f}"
        assert "transition-all" not in lower_txt and "transition: all" not in lower_txt, f"transition-all in {f}"

    assert "overscroll-contain" in shell
    assert "w-[min(260px,85vw)]" in shell
    primitives_tsx = (web_src / "components" / "ui" / "primitives.tsx").read_text(encoding="utf-8")
    assert "text-base" in primitives_tsx
    assert "sm:text-sm" in primitives_tsx
    assert "export function PageHeader" in primitives_tsx

    # All 5 dashboard screens must use unified PageHeader, max-w-7xl, mobile-safe tables and sentence-case headers
    for screen in ("overview", "courses", "videos", "questions", "ops"):
        screen_tsx = (web_src / "app" / screen / "page.tsx").read_text(encoding="utf-8")
        assert "<PageHeader" in screen_tsx, f"Missing PageHeader in {screen}/page.tsx"
        assert "max-w-7xl space-y-6" in screen_tsx, f"Expected max-w-7xl space-y-6 container in {screen}/page.tsx"
        assert "uppercase tracking-wide" not in screen_tsx, f"Tracked-caps thead remaining in {screen}/page.tsx"
        assert "overscroll-x-contain" in screen_tsx, f"Missing overscroll-x-contain in {screen}/page.tsx"
        assert 'scope="col"' in screen_tsx, f"Missing scope='col' on table headers in {screen}/page.tsx"
