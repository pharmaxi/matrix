import { useState, useCallback, useRef, useEffect } from "react";
import { generateReport, pollReportStatus, downloadReport } from "../lib/api";

type DownloadPhase = "idle" | "submitting" | "polling" | "downloading" | "success" | "error";

interface UseReportDownloadOptions {
  taskId: string;
  drugName: string;
  format?: "word" | "pdf" | "markdown";
  pollInterval?: number;
  onProgress?: (phase: DownloadPhase, message?: string) => void;
  onComplete?: () => void;
  onError?: (error: Error) => void;
}

interface UseReportDownloadReturn {
  phase: DownloadPhase;
  progress: number;
  message: string;
  startDownload: () => Promise<void>;
  reset: () => void;
}

export function useReportDownload({
  taskId,
  drugName,
  format = "word",
  pollInterval = 1500,
  onProgress,
  onComplete,
  onError,
}: UseReportDownloadOptions): UseReportDownloadReturn {
  const [phase, setPhase] = useState<DownloadPhase>("idle");
  const [progress, setProgress] = useState(0);
  const [message, setMessage] = useState("");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const updatePhase = useCallback(
    (newPhase: DownloadPhase, msg?: string) => {
      setPhase(newPhase);
      setMessage(msg || "");
      onProgress?.(newPhase, msg);
    },
    [onProgress]
  );

  const cleanup = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  useEffect(() => {
    return cleanup;
  }, [cleanup]);

  const startDownload = useCallback(async () => {
    if (!taskId || phase === "submitting" || phase === "polling" || phase === "downloading") return;

    try {
      updatePhase("submitting", "正在提交报告生成请求...");
      setProgress(10);

      const reportRes = await generateReport({ task_id: taskId, format });

      if (reportRes.status === "error") {
        throw new Error(reportRes.error || "报告生成失败");
      }

      if (reportRes.status === "completed" && reportRes.download_url) {
        updatePhase("downloading", "正在下载报告...");
        setProgress(80);

        const blob = await downloadReport(taskId);
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${drugName}_report.${format === "word" ? "docx" : format}`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);

        setProgress(100);
        updatePhase("success", "报告下载完成");
        onComplete?.();
        return;
      }

      updatePhase("polling", "等待报告生成完成...");
      setProgress(30);

      let elapsed = 0;
      const maxWait = 120000;
      pollRef.current = setInterval(async () => {
        try {
          elapsed += pollInterval;
          const statusRes = await pollReportStatus(reportRes.report_id);
          const pct = Math.min(30 + Math.round((elapsed / maxWait) * 50), 80);
          setProgress(pct);

          if (statusRes.status === "available" || elapsed >= maxWait) {
            cleanup();

            if (elapsed >= maxWait && statusRes.status !== "available") {
              throw new Error("报告生成超时，请重试");
            }

            updatePhase("downloading", "正在下载报告...");
            setProgress(85);

            const blob = await downloadReport(taskId);
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `${drugName}_report.${format === "word" ? "docx" : format}`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);

            setProgress(100);
            updatePhase("success", "报告下载完成");
            onComplete?.();
          }
        } catch (err) {
          cleanup();
          const error = err instanceof Error ? err : new Error(String(err));
          updatePhase("error", error.message);
          onError?.(error);
        }
      }, pollInterval);
    } catch (err) {
      cleanup();
      const error = err instanceof Error ? err : new Error(String(err));
      updatePhase("error", error.message);
      onError?.(error);
    }
  }, [
    taskId,
    drugName,
    format,
    pollInterval,
    phase,
    updatePhase,
    cleanup,
    onComplete,
    onError,
  ]);

  const reset = useCallback(() => {
    cleanup();
    setPhase("idle");
    setProgress(0);
    setMessage("");
  }, [cleanup]);

  return { phase, progress, message, startDownload, reset };
}

export type { DownloadPhase };
