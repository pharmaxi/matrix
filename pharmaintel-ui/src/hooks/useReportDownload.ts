import { useState, useCallback } from "react";
import { downloadReport } from "../lib/api";

type DownloadPhase = "idle" | "submitting" | "polling" | "downloading" | "success" | "error";
interface UseReportDownloadOptions {
  taskId: string; drugName: string; format?: "word" | "pdf" | "markdown"; pollInterval?: number;
  onProgress?: (phase: DownloadPhase, message?: string) => void; onComplete?: () => void; onError?: (error: Error) => void;
}
export function useReportDownload({ taskId, drugName, format = "word", onProgress, onComplete, onError }: UseReportDownloadOptions) {
  const [phase, setPhase] = useState<DownloadPhase>("idle");
  const [progress, setProgress] = useState(0);
  const [message, setMessage] = useState("");
  const startDownload = useCallback(async () => {
    if (!taskId || phase === "downloading") return;
    try {
      if (format === "pdf") throw new Error("暂不支持 PDF 下载，请选择 Word 或 Markdown");
      setPhase("downloading"); setProgress(20); setMessage("正在下载报告..."); onProgress?.("downloading", "正在下载报告...");
      const blob = await downloadReport(taskId, format === "word" ? "docx" : "standard");
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a"); link.href = url; link.download = `${drugName}_report.${format === "word" ? "docx" : "md"}`; link.click(); URL.revokeObjectURL(url);
      setPhase("success"); setProgress(100); setMessage("报告下载完成"); onProgress?.("success", "报告下载完成"); onComplete?.();
    } catch (err) {
      const error = err instanceof Error ? err : new Error(String(err)); setPhase("error"); setMessage(error.message); onProgress?.("error", error.message); onError?.(error);
    }
  }, [taskId, drugName, format, phase, onProgress, onComplete, onError]);
  const reset = useCallback(() => { setPhase("idle"); setProgress(0); setMessage(""); }, []);
  return { phase, progress, message, startDownload, reset };
}
export type { DownloadPhase };
