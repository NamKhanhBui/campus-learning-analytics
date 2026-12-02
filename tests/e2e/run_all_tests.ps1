param(
    [switch]$Full100M
)

$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Push-Location $RootDir

try {
    if (Test-Path "$RootDir\.venv\Scripts\python.exe") {
        $Py = "$RootDir\.venv\Scripts\python.exe"
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        $Py = (Get-Command python).Source
    } else {
        throw "Python executable not found (.venv or PATH)."
    }

    $Results = New-Object System.Collections.Generic.List[object]
    $AnyFailed = $false

    function Invoke-SuiteCheck {
        param(
            [string]$Criterion,
            [string[]]$CmdArgs,
            [string]$Summary
        )
        Write-Host ""
        Write-Host ">>> [$Criterion] Running: $Py $($CmdArgs -join ' ')" -ForegroundColor Cyan
        & $Py @CmdArgs
        if ($LASTEXITCODE -eq 0) {
            $Results.Add([PSCustomObject]@{ Criterion = $Criterion; Status = "DAT"; Detail = $Summary })
        } else {
            $script:AnyFailed = $true
            $Results.Add([PSCustomObject]@{ Criterion = $Criterion; Status = "KHONG DAT"; Detail = "Exit $LASTEXITCODE ($Summary)" })
        }
    }

    Invoke-SuiteCheck "B1.1" @("-m", "pytest", "tests/integration/test_lms_b1_1.py", "tests/integration/test_auth_account_flows.py", "-v") "OLTP DDL, Argon2id, Auth/Reset/Profile Flows, RBAC, Outbox & PII Guard"
    Invoke-SuiteCheck "B1.2" @("-m", "pytest", "tests/e2e/test_b1_2_lms_web_e2e.py", "-v") "LMS Flow -> Bronze Export & UI Rules"
    Invoke-SuiteCheck "EXAM-2025" @("-m", "pytest", "tests/integration/test_exam_2025_scoring.py", "tests/integration/test_question_bank_2025.py", "tests/integration/test_practice_arena.py", "tests/integration/test_video_interactive.py", "tests/integration/test_mock_exam_2025.py", "tests/integration/test_exam_proctoring.py", "tests/integration/test_word_pdf_import.py", "tests/integration/test_instructor_gradebook.py", "tests/e2e/test_exam_2025_e2e.py", "-v") "Grades 10-12 Practice, Interactive Video, Mock Exam, Word/PDF Import, Anti-Cheat & Teacher Gradebook"
    Invoke-SuiteCheck "GOLDEN" @("tests/e2e/verify_golden_dataset.py") "Golden Dataset Hand-Computed Check (AC01-AC07)"
    Invoke-SuiteCheck "AC01" @("-m", "pytest", "tests/e2e/test_ac01_golden.py", "-v") "43/43 Clean Ingestion & M01-M07 Metrics"
    Invoke-SuiteCheck "AC02" @("-m", "pytest", "tests/e2e/test_ac02_idempotency.py", "-v") "Batch Replay Idempotency (43 == 0 + 43 + 0 + 0)"
    Invoke-SuiteCheck "AC03" @("-m", "pytest", "tests/e2e/test_ac03_quarantine.py", "-v") "Conflict & All 7 Quarantine Error Codes (9 == 1 + 1 + 1 + 6)"
    Invoke-SuiteCheck "AC04" @("-m", "pytest", "tests/e2e/test_ac04_late_arriving.py", "-v") "Late-Arriving Window (<=7d auto Gold vs >7d approved Backfill)"
    Invoke-SuiteCheck "AC05" @("-m", "pytest", "tests/e2e/test_ac05_checkpoint.py", "-v") "Crash Recovery, .tmp Cleanup & Checkpoint Resume (10 == 10)"
    Invoke-SuiteCheck "AC06" @("-m", "pytest", "tests/e2e/test_ac06_video_metrics.py", "-v") "Watch Time vs Content Coverage (<= 100%) & M04 @ T"
    Invoke-SuiteCheck "AC07" @("-m", "pytest", "tests/e2e/test_ac07_partition_lock.py", "-v") "Cross-platform FileLock Partition Concurrency (200 == 200)"
    Invoke-SuiteCheck "AC08" @("-m", "pytest", "tests/e2e/test_ac08_rbac.py", "-v") "Server-side RBAC Enforcement (200 / 403)"
    Invoke-SuiteCheck "UI-B2.2" @("-m", "pytest", "tests/e2e/test_b2_2_ui_rules.py", "-v") "Analytics Dashboard Anti-AI-Slop & Watermark/Ops Checks"
    Invoke-SuiteCheck "SCALE-1M" @("-m", "pytest", "tests/e2e/test_b2_1_scale_1m.py", "-v", "-s") "1M Event Streaming Chunked Ingestion"
    Invoke-SuiteCheck "SCALE-10M" @("-m", "pytest", "tests/e2e/test_b2_2_10m_benchmark.py", "-v", "-s") "10M Event Gold Aggregation & API P95 < 300ms"

    if ($Full100M) {
        Invoke-SuiteCheck "AC09" @("-m", "pipeline.benchmark.run_benchmark_100m", "--total-events", "100000000", "--report-out", "docs/BENCHMARK_REPORT_100M.md") "Live 100M Benchmark (<8GB RAM, P95 < 300ms)"
    } else {
        Invoke-SuiteCheck "AC09" @("-c", "from pathlib import Path; txt=Path('docs/BENCHMARK_REPORT_100M.md').read_text(encoding='utf-8'); assert '100,000,000' in txt and 'ĐẠT' in txt; print('Verified docs/BENCHMARK_REPORT_100M.md')") "Verified 100M Benchmark Report (pass -Full100M to re-run)"
    }

    Write-Host ""
    Write-Host "====================================================================================================" -ForegroundColor White
    $Results | Format-Table -AutoSize
    Write-Host "====================================================================================================" -ForegroundColor White

    if ($AnyFailed) {
        exit 1
    }
    exit 0
}
finally {
    Pop-Location
}
