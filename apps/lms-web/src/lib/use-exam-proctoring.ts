"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch } from "@/lib/api-client";

export type ViolationType =
  | "tab_switch"
  | "window_blur"
  | "fullscreen_exit"
  | "copy_attempt"
  | "paste_attempt"
  | "context_menu"
  | "devtools_shortcut";

export interface ViolationResult {
  session_id: string;
  status: string;
  violation_count: number;
  max_violations: number;
  auto_submitted: boolean;
  total_score: number | null;
}

interface UseExamProctoringOptions {
  sessionId: string;
  enabled: boolean;
  initialViolations?: number;
  maxViolations?: number;
  onAutoSubmitted?: (res: ViolationResult) => void;
}

const DEBOUNCE_MS = 1500;

export function useExamProctoring({
  sessionId,
  enabled,
  initialViolations = 0,
  maxViolations = 3,
  onAutoSubmitted,
}: UseExamProctoringOptions) {
  const [violationCount, setViolationCount] = useState(initialViolations);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [lastWarning, setLastWarning] = useState<string | null>(null);
  const lastFocusViolationAtRef = useRef<number>(0);

  useEffect(() => {
    setViolationCount(initialViolations);
  }, [initialViolations]);

  const reportViolation = useCallback(
    async (type: ViolationType, detail: Record<string, unknown> = {}, debounced = false) => {
      if (!enabled || !sessionId) return;
      const now = Date.now();
      if (debounced && now - lastFocusViolationAtRef.current < DEBOUNCE_MS) {
        return;
      }
      if (debounced) {
        lastFocusViolationAtRef.current = now;
      }

      const labels: Record<ViolationType, string> = {
        tab_switch: "Chuyển sang tab hoặc cửa sổ khác",
        window_blur: "Mất tiêu điểm khỏi màn hình làm bài",
        fullscreen_exit: "Thoát chế độ toàn màn hình bắt buộc",
        copy_attempt: "Thao tác sao chép (Copy) bị chặn",
        paste_attempt: "Thao tác dán (Paste) bị chặn",
        context_menu: "Nhấn chuột phải bị vô hiệu hóa trong phòng thi",
        devtools_shortcut: "Phím tắt công cụ lập trình viên (DevTools) bị chặn",
      };
      setLastWarning(labels[type]);

      try {
        const res = await apiFetch<ViolationResult>(
          `/mock-exams/sessions/${encodeURIComponent(sessionId)}/violations`,
          {
            method: "POST",
            body: JSON.stringify({ violation_type: type, detail_json: detail }),
          }
        );
        setViolationCount(res.violation_count);
        if (res.auto_submitted) {
          onAutoSubmitted?.(res);
        }
      } catch {
        // Ignore transient network failures if session already finalized
      }
    },
    [enabled, sessionId, onAutoSubmitted]
  );

  const requestFullscreen = useCallback(async () => {
    if (typeof document === "undefined") return false;
    try {
      if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
        await document.documentElement.requestFullscreen();
      }
      setIsFullscreen(Boolean(document.fullscreenElement));
      return true;
    } catch {
      setIsFullscreen(false);
      return false;
    }
  }, []);

  useEffect(() => {
    if (typeof document === "undefined") return;
    setIsFullscreen(Boolean(document.fullscreenElement));

    if (!enabled) return;

    const handleVisibility = () => {
      if (document.hidden) {
        void reportViolation("tab_switch", { at: new Date().toISOString() }, true);
      }
    };

    const handleBlur = () => {
      void reportViolation("window_blur", { at: new Date().toISOString() }, true);
    };

    const handleFullscreenChange = () => {
      const fs = Boolean(document.fullscreenElement);
      setIsFullscreen(fs);
      if (!fs) {
        void reportViolation("fullscreen_exit", { at: new Date().toISOString() }, true);
      }
    };

    const handleCopy = (e: ClipboardEvent) => {
      e.preventDefault();
      void reportViolation("copy_attempt", {}, true);
    };

    const handlePaste = (e: ClipboardEvent) => {
      e.preventDefault();
      void reportViolation("paste_attempt", {}, true);
    };

    const handleContextMenu = (e: MouseEvent) => {
      e.preventDefault();
      void reportViolation("context_menu", {}, true);
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      const key = e.key.toUpperCase();
      const isDevTools =
        key === "F12" ||
        ((e.ctrlKey || e.metaKey) && e.shiftKey && ["I", "J", "C"].includes(key)) ||
        ((e.ctrlKey || e.metaKey) && key === "U");
      if (isDevTools) {
        e.preventDefault();
        void reportViolation("devtools_shortcut", { key }, true);
      }
    };

    document.addEventListener("visibilitychange", handleVisibility);
    window.addEventListener("blur", handleBlur);
    document.addEventListener("fullscreenchange", handleFullscreenChange);
    document.addEventListener("copy", handleCopy);
    document.addEventListener("cut", handleCopy);
    document.addEventListener("paste", handlePaste);
    document.addEventListener("contextmenu", handleContextMenu);
    window.addEventListener("keydown", handleKeyDown);

    return () => {
      document.removeEventListener("visibilitychange", handleVisibility);
      window.removeEventListener("blur", handleBlur);
      document.removeEventListener("fullscreenchange", handleFullscreenChange);
      document.removeEventListener("copy", handleCopy);
      document.removeEventListener("cut", handleCopy);
      document.removeEventListener("paste", handlePaste);
      document.removeEventListener("contextmenu", handleContextMenu);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [enabled, reportViolation]);

  return {
    violationCount,
    maxViolations,
    isFullscreen,
    lastWarning,
    requestFullscreen,
  };
}
