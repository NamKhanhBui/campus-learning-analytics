"use client";

import React, { useCallback, useEffect, useState } from "react";
import { analyticsFetch } from "@/lib/analytics-api";
import { formatNumber } from "@/lib/utils";
import { AnalyticsShell } from "@/components/layout/analytics-shell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  PageHeader,
  Select,
  Skeleton,
} from "@/components/ui/primitives";

interface BatchManifestRow {
  batch_id: string;
  status: string;
  checksum: string | null;
  last_completed_chunk?: number;
  total_received: number;
  valid_clean: number;
  duplicate_ignored: number;
  conflict_quarantined: number;
  invalid_quarantined: number;
  backfill_events_count?: number;
  completed_at_utc?: string;
}

interface PendingBackfillDate {
  event_date: string;
  pending_events: number;
  min_lag_days: number;
  max_lag_days: number;
}

interface BackfillAuditItem {
  backfill_id: string;
  approved_by: string;
  approved_at_utc: string;
  target_dates: string[];
  promoted_events: number;
}

interface QuarantineItem {
  batch_id: string;
  row_number: number;
  event_id: string | null;
  error_code: string;
  error_detail: string;
  raw_payload: string;
}

const ERROR_CODES = [
  "ERR_JSON_INVALID",
  "ERR_MISSING_REQUIRED_FIELD",
  "ERR_SCHEMA_VERSION_UNSUPPORTED",
  "ERR_INVALID_TIMESTAMP",
  "ERR_FOREIGN_KEY_NOT_FOUND",
  "ERR_EVENT_CONFLICT",
  "ERR_NUMERICAL_OUT_OF_BOUNDS",
];

function statusBadgeVariant(status: string): "success" | "warning" | "danger" {
  if (status === "COMPLETED") return "success";
  if (status === "PROCESSING" || status === "PENDING") return "warning";
  return "danger";
}

export default function OpsPipelinePage() {
  const [totals, setTotals] = useState({
    total_received: 0,
    valid_clean: 0,
    duplicate_ignored: 0,
    conflict_quarantined: 0,
    invalid_quarantined: 0,
  });
  const [batches, setBatches] = useState<BatchManifestRow[]>([]);
  const [pendingTotal, setPendingTotal] = useState(0);
  const [pendingDates, setPendingDates] = useState<PendingBackfillDate[]>([]);
  const [auditHistory, setAuditHistory] = useState<BackfillAuditItem[]>([]);
  const [approverName, setApproverName] = useState("data_ops_lead");
  const [approving, setApproving] = useState(false);
  const [quarantine, setQuarantine] = useState<QuarantineItem[]>([]);
  const [errorCode, setErrorCode] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAllOps = useCallback(async () => {
    setLoading(true);
    try {
      const [batchRes, bfRes] = await Promise.all([
        analyticsFetch<{ totals: typeof totals; batches: BatchManifestRow[] }>("/ops/batches"),
        analyticsFetch<{
          total_pending_events: number;
          dates: PendingBackfillDate[];
          audit_history: BackfillAuditItem[];
        }>("/ops/backfill-pending"),
      ]);
      setTotals(batchRes.totals);
      setBatches(batchRes.batches);
      setPendingTotal(bfRes.total_pending_events);
      setPendingDates(bfRes.dates);
      setAuditHistory(bfRes.audit_history);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được trạng thái pipeline");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAllOps();
  }, [loadAllOps]);

  useEffect(() => {
    const qs = errorCode ? `?error_code=${encodeURIComponent(errorCode)}` : "";
    analyticsFetch<{ items: QuarantineItem[] }>(`/ops/quarantine${qs}`)
      .then((res) => setQuarantine(res.items))
      .catch(() => setQuarantine([]));
  }, [errorCode]);

  async function handleApproveBackfill(targetDates?: string[]) {
    if (!approverName.trim()) {
      setError("Vui lòng nhập danh tính người phê duyệt trước khi chạy Backfill.");
      return;
    }
    setApproving(true);
    try {
      await analyticsFetch("/ops/backfill/approve", {
        method: "POST",
        body: JSON.stringify({
          target_dates: targetDates ?? null,
          approved: true,
          approved_by: approverName.trim(),
        }),
      });
      await loadAllOps();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể phê duyệt Backfill");
    } finally {
      setApproving(false);
    }
  }

  const balanced =
    totals.total_received ===
    totals.valid_clean +
      totals.duplicate_ignored +
      totals.conflict_quarantined +
      totals.invalid_quarantined;

  return (
    <AnalyticsShell title="Vận hành Dữ liệu & Đối soát">
      <div className="mx-auto max-w-7xl space-y-6">
        <PageHeader
          title="Vận hành Dữ liệu & Đối soát Pipeline"
          description="Giám sát phương trình cân bằng dữ liệu, checkpoint lô nạp (batch_manifest), backfill quá 7 ngày và kho Quarantine."
        />

        {error ? (
          <div role="alert" className="rounded-md border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]">
            {error}
          </div>
        ) : null}

        {loading ? (
          <div className="space-y-4">
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : (
          <>
            {/* Reconciliation Equation Bar */}
            <Card>
              <CardHeader className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle>Phương trình Cân bằng Dữ liệu</CardTitle>
                <Badge variant={balanced ? "success" : "danger"}>
                  {balanced ? "Đối soát cân bằng 100%" : "Phát hiện sai lệch"}
                </Badge>
              </CardHeader>
              <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
                <div className="rounded-md border border-[#E2E8F0] bg-[#FAFAFA] p-3">
                  <p className="text-[11px] text-[#64748B]">Tổng nhận</p>
                  <p className="mt-1 font-mono-num text-lg font-semibold text-[#0F172A]">
                    {formatNumber(totals.total_received)}
                  </p>
                </div>
                <div className="rounded-md border border-[#A7F3D0] bg-[#ECFDF5] p-3">
                  <p className="text-[11px] text-[#047857]">Hợp lệ mới (Silver)</p>
                  <p className="mt-1 font-mono-num text-lg font-semibold text-[#047857]">
                    {formatNumber(totals.valid_clean)}
                  </p>
                </div>
                <div className="rounded-md border border-[#E2E8F0] bg-[#FFFFFF] p-3">
                  <p className="text-[11px] text-[#64748B]">Trùng lặp (Duplicate)</p>
                  <p className="mt-1 font-mono-num text-lg font-semibold text-[#475569]">
                    {formatNumber(totals.duplicate_ignored)}
                  </p>
                </div>
                <div className="rounded-md border border-[#FDE68A] bg-[#FFFBEB] p-3">
                  <p className="text-[11px] text-[#B45309]">Xung đột (Conflict)</p>
                  <p className="mt-1 font-mono-num text-lg font-semibold text-[#B45309]">
                    {formatNumber(totals.conflict_quarantined)}
                  </p>
                </div>
                <div className="rounded-md border border-[#FECACA] bg-[#FEF2F2] p-3">
                  <p className="text-[11px] text-[#B91C1C]">Cách ly (Invalid)</p>
                  <p className="mt-1 font-mono-num text-lg font-semibold text-[#B91C1C]">
                    {formatNumber(totals.invalid_quarantined)}
                  </p>
                </div>
              </CardContent>
            </Card>

            {/* >7-day Late Events Pending Backfill & Approval */}
            <Card>
              <CardHeader className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle>Sự kiện đến trễ quá 7 ngày (Chờ Backfill phê duyệt)</CardTitle>
                  <p className="mt-0.5 text-xs text-[#64748B]">
                    Các bản ghi gắn cờ requires_backfill = TRUE chưa làm thay đổi Gold/Dashboard cho tới khi được phê duyệt.
                  </p>
                </div>
                <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
                  <Badge variant={pendingTotal > 0 ? "warning" : "success"} className="font-mono-num">
                    Chờ duyệt: {formatNumber(pendingTotal)} sự kiện
                  </Badge>
                  {pendingDates.length > 0 ? (
                    <>
                      <Input
                        aria-label="Người phê duyệt Backfill"
                        value={approverName}
                        onChange={(e) => setApproverName(e.target.value)}
                        placeholder="Người phê duyệt"
                        className="w-full sm:h-8 sm:w-44 sm:text-xs"
                      />
                      <Button size="sm" className="w-full sm:w-auto" disabled={approving} onClick={() => handleApproveBackfill()}>
                        {approving ? "Đang xử lý..." : "Phê duyệt & Chạy Backfill"}
                      </Button>
                    </>
                  ) : null}
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                {pendingDates.length === 0 ? (
                  <EmptyState
                    title="Không có sự kiện quá 7 ngày chờ backfill"
                    description="Toàn bộ sự kiện hợp lệ đã đồng bộ với cửa sổ Watermark hiện tại."
                  />
                ) : (
                  <div className="overflow-x-auto overscroll-x-contain">
                    <table className="w-full border-collapse text-left text-sm">
                      <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs font-semibold text-[#475569]">
                        <tr>
                          <th scope="col" className="whitespace-nowrap px-4 py-2.5">Ngày nghiệp vụ (UTC+7)</th>
                          <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Số sự kiện chờ</th>
                          <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Độ trễ (ngày)</th>
                          <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Hành động</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E2E8F0]">
                        {pendingDates.map((d) => (
                          <tr key={d.event_date} className="transition-colors hover:bg-[#F8FAFC]">
                            <td className="px-4 py-2.5 font-mono-num text-xs font-semibold text-[#1E3A8A]">
                              {d.event_date}
                            </td>
                            <td className="px-4 py-2.5 text-right font-mono-num text-xs">
                              {formatNumber(d.pending_events)}
                            </td>
                            <td className="px-4 py-2.5 text-right font-mono-num text-xs text-[#B45309]">
                              {d.min_lag_days} → {d.max_lag_days} ngày
                            </td>
                            <td className="px-4 py-2.5 text-right">
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={approving}
                                onClick={() => handleApproveBackfill([d.event_date])}
                              >
                                Duyệt phân vùng này
                              </Button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {auditHistory.length > 0 ? (
                  <div className="border-t border-[#E2E8F0] pt-3">
                    <p className="mb-2 text-xs font-semibold text-[#475569]">Lịch sử Backfill đã phê duyệt</p>
                    <div className="space-y-1.5">
                      {auditHistory.slice(0, 5).map((a) => (
                        <div
                          key={a.backfill_id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#E2E8F0] bg-[#FAFAFA] px-3 py-2 text-xs"
                        >
                          <span className="font-mono-num font-semibold text-[#047857]">{a.backfill_id}</span>
                          <span className="text-[#475569]">Người duyệt: {a.approved_by}</span>
                          <span className="font-mono-num text-[#64748B]">
                            Phân vùng: {a.target_dates.join(", ")} ({formatNumber(a.promoted_events)} bản ghi)
                          </span>
                          <span className="font-mono-num text-[#64748B]">{a.approved_at_utc}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}
              </CardContent>
            </Card>

            {/* batch_manifest History Table */}
            <Card>
              <CardHeader>
                <CardTitle>Lịch sử Lô nạp & Checkpoint (batch_manifest)</CardTitle>
              </CardHeader>
              {batches.length === 0 ? (
                <CardContent>
                  <EmptyState title="Chưa có lô nạp nào" description="Chưa ghi nhận manifest nạp dữ liệu trong tầng Clean." />
                </CardContent>
              ) : (
                <div className="overflow-x-auto overscroll-x-contain">
                  <table className="w-full border-collapse text-left text-sm">
                    <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs font-semibold text-[#475569]">
                      <tr>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Batch ID</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Trạng thái</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Checkpoint</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Checksum (SHA-256)</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Tổng nhận</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Sạch</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Trùng</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Xung đột</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Lỗi</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0]">
                      {batches.map((b) => (
                        <tr key={b.batch_id} className="transition-colors hover:bg-[#F8FAFC]">
                          <td className="px-4 py-2.5 font-mono-num text-xs font-semibold text-[#1E3A8A]">{b.batch_id}</td>
                          <td className="px-4 py-2.5">
                            <Badge variant={statusBadgeVariant(b.status)}>{b.status}</Badge>
                          </td>
                          <td className="px-4 py-2.5 text-right font-mono-num text-xs text-[#475569]">
                            Chunk {b.last_completed_chunk ?? 0}
                          </td>
                          <td className="px-4 py-2.5 font-mono-num text-xs text-[#64748B]">
                            {b.checksum ? `${b.checksum.slice(0, 12)}...` : "N/A"}
                          </td>
                          <td className="px-4 py-2.5 text-right font-mono-num text-xs">{formatNumber(b.total_received)}</td>
                          <td className="px-4 py-2.5 text-right font-mono-num text-xs text-[#047857]">{formatNumber(b.valid_clean)}</td>
                          <td className="px-4 py-2.5 text-right font-mono-num text-xs">{formatNumber(b.duplicate_ignored)}</td>
                          <td className="px-4 py-2.5 text-right font-mono-num text-xs text-[#B45309]">{formatNumber(b.conflict_quarantined)}</td>
                          <td className="px-4 py-2.5 text-right font-mono-num text-xs text-[#B91C1C]">{formatNumber(b.invalid_quarantined)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            {/* Quarantine Inspector */}
            <Card>
              <CardHeader className="flex flex-wrap items-center justify-between gap-3">
                <CardTitle>Trình kiểm tra Bản ghi Cách ly (Quarantine Store)</CardTitle>
                <Select
                  aria-label="Lọc theo mã lỗi"
                  value={errorCode}
                  onChange={(e) => setErrorCode(e.target.value)}
                  className="w-full sm:w-56"
                >
                  <option value="">Tất cả 7 mã lỗi</option>
                  {ERROR_CODES.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </Select>
              </CardHeader>
              {quarantine.length === 0 ? (
                <CardContent>
                  <EmptyState title="Kho Quarantine trống" description="Không có bản ghi lỗi khớp bộ lọc hiện tại." />
                </CardContent>
              ) : (
                <div className="overflow-x-auto overscroll-x-contain">
                  <table className="w-full border-collapse text-left text-sm">
                    <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs font-semibold text-[#475569]">
                      <tr>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Batch</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5 text-right">Dòng</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Mã lỗi</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Event ID</th>
                        <th scope="col" className="whitespace-nowrap px-4 py-2.5">Raw Payload</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0]">
                      {quarantine.map((item, idx) => (
                        <tr key={`${item.batch_id}-${item.row_number}-${idx}`} className="transition-colors hover:bg-[#F8FAFC]">
                          <td className="px-4 py-2.5 font-mono-num text-xs">{item.batch_id}</td>
                          <td className="px-4 py-2.5 text-right font-mono-num text-xs">{item.row_number}</td>
                          <td className="px-4 py-2.5">
                            <Badge variant="danger" className="font-mono-num">{item.error_code}</Badge>
                          </td>
                          <td className="px-4 py-2.5 font-mono-num text-xs text-[#475569]">
                            {item.event_id ?? "N/A"}
                          </td>
                          <td className="max-w-md truncate px-4 py-2.5 font-mono-num text-[11px] text-[#475569]">
                            {item.raw_payload}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </>
        )}
      </div>
    </AnalyticsShell>
  );
}
