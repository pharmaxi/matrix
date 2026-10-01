import { useMemo, useState, useEffect } from "react";
import { type DataSourceStatusType } from "../lib/api";
import { sourceStats } from "../lib/sourceProgress";

export interface DataSourceStatus {
  id: string;
  name: string;
  icon?: string;
  status: DataSourceStatusType;
  message?: string;
  elapsed?: number;
}

interface DataSourceProgressProps {
  sources: DataSourceStatus[];
  startTime?: number;
  estimatedDuration?: number;
}

const statusConfig: Record<DataSourceStatusType, { icon: string; colorClass: string; label: string }> = {
  pending: { icon: "⏳", colorClass: "text-muted-foreground", label: "等待中" },
  running: { icon: "🔄", colorClass: "text-info", label: "查询中" },
  success: { icon: "✅", colorClass: "text-success", label: "成功" },
  partial: { icon: "⚠️", colorClass: "text-warning", label: "已结束 · 部分获取" },
  error: { icon: "❌", colorClass: "text-destructive", label: "失败" },
  not_found: { icon: "🔍", colorClass: "text-warning", label: "无数据" },
};

export default function DataSourceProgress({ sources, startTime, estimatedDuration = 60 }: DataSourceProgressProps) {
  const stats = useMemo(() => sourceStats(sources), [sources]);

  const percentage = stats.total > 0 ? Math.round((stats.completed / stats.total) * 100) : 0;

  const [elapsedTime, setElapsedTime] = useState(0);

  useEffect(() => {
    if (!startTime) {
      setElapsedTime(0);
      return;
    }
    setElapsedTime(Math.floor((Date.now() - startTime) / 1000));
    const interval = setInterval(() => {
      setElapsedTime(Math.floor((Date.now() - startTime) / 1000));
    }, 1000);
    return () => clearInterval(interval);
  }, [startTime]);

  const estimatedRemaining = useMemo(() => {
    if (!startTime || stats.completed === 0) return estimatedDuration;
    const avgTimePerSource = elapsedTime / stats.completed;
    const remaining = stats.total - stats.completed;
    return Math.max(0, Math.round(avgTimePerSource * remaining));
  }, [startTime, stats, estimatedDuration, elapsedTime]);

  const formatTime = (seconds: number) => {
    if (seconds < 60) return `${seconds}秒`;
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}分${secs}秒`;
  };

  return (
    <div className="card p-4 animate-fadeIn">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-semibold text-foreground flex items-center gap-2">
          <span>📊</span> 查询进度 ({stats.completed}/{stats.total})
        </h3>
        <div className="flex items-center gap-4 text-xs text-muted-foreground">
          {startTime && (
            <>
              <span>已用 {formatTime(elapsedTime)}</span>
              <span>预估剩余 {formatTime(estimatedRemaining)}</span>
            </>
          )}
        </div>
      </div>

      <div className="mb-4">
        <div className="flex items-center justify-between text-xs text-muted-foreground mb-1">
          <span>{stats.completed} / {stats.total} 数据源已完成</span>
          <span>{percentage}%</span>
        </div>
        <div className="w-full bg-muted rounded h-2 overflow-hidden">
          <div
            className="h-full bg-primary rounded transition-all duration-300"
            style={{ width: `${percentage}%` }}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {sources.map((source) => {
          const config = statusConfig[source.status] || statusConfig.pending;

          return (
            <div
              key={source.id}
              className={`flex items-center p-3 rounded-lg border transition-all duration-300 ${
                source.status === "running"
                  ? "border-info/50 bg-info/10"
                  : source.status === "success"
                  ? "border-success/50 bg-success/10"
                  : source.status === "error"
                  ? "border-destructive/50 bg-destructive/10"
                  : source.status === "not_found" || source.status === "partial"
                  ? "border-warning/50 bg-warning/10"
                  : "border-border bg-muted/30"
              }`}
            >
              <span className="text-xl mr-3 flex-shrink-0">
                {source.icon || config.icon}
              </span>

              <div className="flex-1 min-w-0">
                <div className={`font-medium text-sm ${config.colorClass} truncate`}>
                  {source.name}
                </div>
                {source.message && (
                  <div className="text-xs text-muted-foreground truncate">
                    {source.message}
                    {source.elapsed !== undefined && ` (${source.elapsed}s)`}
                  </div>
                )}
                {!source.message && source.elapsed !== undefined && (
                  <div className="text-xs text-muted-foreground truncate">
                    ({source.elapsed}s)
                  </div>
                )}
              </div>

              <div className="flex-shrink-0 ml-2">
                {source.status === "pending" && (
                  <span className="text-xs text-muted-foreground">等待中</span>
                )}
                {source.status === "running" && (
                  <span className="flex items-center gap-1 text-xs text-info">
                    <svg className="w-3 h-3 animate-spin" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.37 0 0 5.37 0 12h4z" />
                    </svg>
                    查询中
                  </span>
                )}
                {source.status === "success" && (
                  <span className="text-xs text-success">✓ 成功</span>
                )}
                {source.status === "partial" && <span className="text-xs text-warning">⚠ 已结束 · 部分获取</span>}
                {source.status === "error" && (
                  <span className="text-xs text-destructive">✗ 失败</span>
                )}
                {source.status === "not_found" && (
                  <span className="text-xs text-warning">无数据</span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {(stats.success > 0 || stats.partial > 0 || stats.error > 0) && (
        <div className="mt-3 flex items-center gap-4 text-xs">
          {stats.success > 0 && (
            <span className="text-success">✓ {stats.success} 成功</span>
          )}
          {stats.error > 0 && (
            <span className="text-destructive">✗ {stats.error} 失败</span>
          )}
          {stats.partial > 0 && <span className="text-warning">⚠ {stats.partial} 部分获取</span>}
        </div>
      )}
    </div>
  );
}
