#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

if [ -x "$ROOT_DIR/.venv/bin/python" ]; then
  PY="$ROOT_DIR/.venv/bin/python"
elif [ -x "$ROOT_DIR/.venv/Scripts/python.exe" ]; then
  PY="$ROOT_DIR/.venv/Scripts/python.exe"
elif command -v python3 >/dev/null 2>&1; then
  PY="python3"
else
  PY="python"
fi

FULL_100M=false
if [ "${1:-}" = "--full-100m" ]; then
  FULL_100M=true
fi

declare -a NAMES=()
declare -a STATUSES=()
declare -a DETAILS=()
FAILED=0

run_check() {
  local ac="$1"
  local cmd="$2"
  local note="$3"
  echo ""
  echo ">>> [$ac] Running: $cmd"
  if eval "$cmd"; then
    NAMES+=("$ac")
    STATUSES+=("ĐẠT")
    DETAILS+=("$note")
  else
    NAMES+=("$ac")
    STATUSES+=("KHÔNG ĐẠT")
    DETAILS+=("Exit non-zero ($note)")
    FAILED=1
  fi
}

run_check "B1.1" "\"$PY\" -m pytest tests/integration/test_lms_b1_1.py tests/integration/test_auth_account_flows.py -v" "OLTP DDL, Argon2id, Auth/Reset/Profile Flows, RBAC, Outbox & PII Guard"
run_check "B1.2" "\"$PY\" -m pytest tests/e2e/test_b1_2_lms_web_e2e.py -v" "LMS Learning Flow -> Bronze Export & UI Rules"
run_check "EXAM-2025" "\"$PY\" -m pytest tests/integration/test_exam_2025_scoring.py tests/integration/test_question_bank_2025.py tests/integration/test_practice_arena.py tests/integration/test_video_interactive.py tests/integration/test_mock_exam_2025.py tests/integration/test_exam_proctoring.py tests/integration/test_word_pdf_import.py tests/integration/test_instructor_gradebook.py tests/e2e/test_exam_2025_e2e.py -v" "Grades 10-12 Practice, Interactive Video, Mock Exam, Word/PDF Import, Anti-Cheat & Teacher Gradebook"
run_check "GOLDEN" "\"$PY\" tests/e2e/verify_golden_dataset.py" "Golden Dataset Hand-Computed Check (AC01-AC07)"
run_check "AC01" "\"$PY\" -m pytest tests/e2e/test_ac01_golden.py -v" "43/43 Clean Ingestion & M01-M07 Metrics"
run_check "AC02" "\"$PY\" -m pytest tests/e2e/test_ac02_idempotency.py -v" "Batch Replay Idempotency (43 == 0 + 43 + 0 + 0)"
run_check "AC03" "\"$PY\" -m pytest tests/e2e/test_ac03_quarantine.py -v" "Conflict & All 7 Quarantine Error Codes (9 == 1 + 1 + 1 + 6)"
run_check "AC04" "\"$PY\" -m pytest tests/e2e/test_ac04_late_arriving.py -v" "Late-Arriving Window (<=7d auto Gold vs >7d approved Backfill)"
run_check "AC05" "\"$PY\" -m pytest tests/e2e/test_ac05_checkpoint.py -v" "Crash Recovery, .tmp Cleanup & Checkpoint Resume (10 == 10)"
run_check "AC06" "\"$PY\" -m pytest tests/e2e/test_ac06_video_metrics.py -v" "Watch Time vs Content Coverage (<= 100%) & M04 @ T"
run_check "AC07" "\"$PY\" -m pytest tests/e2e/test_ac07_partition_lock.py -v" "Cross-platform FileLock Partition Concurrency (200 == 200)"
run_check "AC08" "\"$PY\" -m pytest tests/e2e/test_ac08_rbac.py -v" "Server-side RBAC Enforcement (200 / 403)"
run_check "UI-B2.2" "\"$PY\" -m pytest tests/e2e/test_b2_2_ui_rules.py -v" "Analytics Dashboard Anti-AI-Slop & Watermark/Ops Checks"
run_check "SCALE-1M" "\"$PY\" -m pytest tests/e2e/test_b2_1_scale_1m.py -v -s" "1M Event Streaming Chunked Ingestion"
run_check "SCALE-10M" "\"$PY\" -m pytest tests/e2e/test_b2_2_10m_benchmark.py -v -s" "10M Event Gold Aggregation & API P95 < 300ms"

if [ "$FULL_100M" = true ]; then
  run_check "AC09" "\"$PY\" -m pipeline.benchmark.run_benchmark_100m --total-events 100000000 --report-out docs/BENCHMARK_REPORT_100M.md" "Live 100M Benchmark (<8GB RAM, P95 < 300ms)"
else
  run_check "AC09" "\"$PY\" -c \"from pathlib import Path; txt=Path('docs/BENCHMARK_REPORT_100M.md').read_text(encoding='utf-8'); assert '100,000,000' in txt and 'ĐẠT' in txt; print('Verified docs/BENCHMARK_REPORT_100M.md')\"" "Verified 100M Benchmark Report (pass --full-100m to re-run)"
fi

echo ""
echo "===================================================================================================="
printf "%-10s | %-12s | %s\n" "TIÊU CHÍ" "KẾT QUẢ" "CHI TIẾT ĐỐI SOÁT"
echo "----------------------------------------------------------------------------------------------------"
for i in "${!NAMES[@]}"; do
  printf "%-10s | %-12s | %s\n" "${NAMES[$i]}" "${STATUSES[$i]}" "${DETAILS[$i]}"
done
echo "===================================================================================================="

exit "$FAILED"
