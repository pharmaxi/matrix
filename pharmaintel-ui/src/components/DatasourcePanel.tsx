import { memo } from "react";
import ReferenceDrugTable from "./ReferenceDrugTable";
import MarkdownTableRenderer from "./MarkdownTableRenderer";
import DataRow from "./DataRow";
import { retrievalStatus } from "../lib/sourceProgress";

function formatDataForDisplay(data: any): string {
  if (data === null || data === undefined) {
    return '';
  }

  if (typeof data === 'object' && data !== null) {
    try {
      return JSON.stringify(data, null, 2);
    } catch (e) {
      return String(data);
    }
  }

  if (Array.isArray(data)) {
    return data.join(', ');
  }

  return String(data);
}

const DatasourcePanel = memo(({
  id,
  name,
  icon,
  status,
  duration,
  data,
  drugName,
  isExpanded,
  onToggle,
}: {
  id: string;
  name: string;
  icon: React.ReactNode;
  status: string;
  duration?: number;
  data?: Record<string, unknown>;
  drugName?: string;
  isExpanded: boolean;
  onToggle: () => void;
}) => {
  const displayStatus = data ? retrievalStatus({ ...data, status: data.status || status }) : status;
  const isSuccess = displayStatus === "success";
  const isPartial = displayStatus === "partial";
  const isError = displayStatus === "error";
  const isNotFound = displayStatus === "not_found";
  const isProblem = isError || isNotFound;

  const localFilePath = drugName ? `sources/${id}/${drugName}.json` : null;

  const borderClass = isSuccess ? "border-l-success" : isPartial ? "border-l-warning" : isProblem ? "border-l-destructive" : "border-l-muted-foreground/30";

  return (
    <div className={`card overflow-hidden border-l-4 ${borderClass} transition-all duration-200`}>
      <button
        onClick={onToggle}
        className="w-full flex items-center justify-between px-4 py-3 hover:bg-muted/30 transition-colors cursor-pointer"
      >
        <div className="flex items-center gap-3">
          <span className="text-lg" aria-hidden="true">{icon}</span>
          <span className="font-medium text-sm text-foreground">{name}</span>
          {isSuccess && <span className="badge badge-success">✓ 成功</span>}
          {isPartial && <span className="badge badge-warning">⚠ 已结束 · 部分获取</span>}
          {isError && <span className="badge badge-danger">✗ 失败</span>}
          {isNotFound && <span className="badge badge-warning">∅ 无数据</span>}
          {duration !== undefined && (
            <span className="text-xs text-muted-foreground">{duration.toFixed(1)}s</span>
          )}
        </div>
        <span className="text-xs text-muted-foreground flex items-center gap-1">
          {isExpanded ? "收起 ▲" : "展开 ▼"}
        </span>
      </button>

      {isExpanded && (
        <div className="px-4 pb-4 animate-fadeIn border-t border-border">
          {data && Object.keys(data).length > 0 ? (
            <div className="mt-3 space-y-0">
              {Object.entries(data).map(([key, value]) => {
                const displayLabel = key.replace(/_/g, ' ');
                if (key === "reference_drugs" && Array.isArray(value) && value.length > 0) {
                  return (
                    <div key={key} className="data-row group">
                      <span className="data-label">{displayLabel}</span>
                      <ReferenceDrugTable drugs={value as Record<string, unknown>[]} />
                    </div>
                  );
                }
                if (key === "markdown_table" && typeof value === "string" && value.includes("|")) {
                  return (
                    <div key={key} className="data-row group">
                      <span className="data-label">{displayLabel}</span>
                      <MarkdownTableRenderer content={value} />
                    </div>
                  );
                }
                const formatted = formatDataForDisplay(value);
                if (key === "reference_drugs" || key === "markdown_table") return null;
                if (formatted && formatted.length > 500 && !formatted.includes("\n")) {
                  return (
                    <details key={key} className="data-row group cursor-pointer">
                      <summary className="flex items-center gap-1 hover:text-primary transition-colors">
                        <span className="data-label">{displayLabel}</span>
                        <span className="text-xs text-muted-foreground">({(formatted.length / 1024).toFixed(1)} KB, 点击展开)</span>
                      </summary>
                      <pre className="mt-2 p-3 bg-muted/30 rounded text-xs overflow-x-auto whitespace-pre-wrap break-all max-h-[300px] overflow-y-auto">{formatted}</pre>
                    </details>
                  );
                }
                return <DataRow key={key} label={displayLabel} value={formatted || "—"} />;
              })}
            </div>
          ) : isError ? (
            <div className="mt-3 p-3 bg-destructive/5 rounded text-sm text-destructive">
              <p>错误详情: 数据源返回异常</p>
              <p className="text-xs mt-1 text-muted-foreground">建议: 稍后重试或检查网络连接</p>
            </div>
          ) : isNotFound ? (
            <div className="mt-3 p-3 bg-warning/5 rounded text-sm text-warning">
              本次检索未找到相关数据；不能据此判断该地区是否批准上市。
            </div>
          ) : (
            <div className="mt-3 p-3 text-sm text-muted-foreground">暂无详细数据</div>
          )}

          {localFilePath && isSuccess && (
            <div className="mt-3 pt-3 border-t border-border">
              <div className="local-file-info flex items-center gap-2 px-3 py-2 bg-emerald-500/5 rounded-md text-xs">
                <span>📁</span>
                <code className="text-emerald-700 dark:text-emerald-400 font-mono break-all">{localFilePath}</code>
                <span className="text-muted-foreground ml-auto">已保存至本地</span>
              </div>
            </div>
          )}

          <div className="flex gap-2 mt-3 pt-3 border-t border-border">
            <button className="btn btn-ghost text-xs h-7 gap-1">
              🔗 查看原文
            </button>
            <button className="btn btn-ghost text-xs h-7 gap-1">
              📋 复制
            </button>
            <button className="btn btn-ghost text-xs h-7 gap-1">
              📥 导出CSV
            </button>
          </div>
        </div>
      )}
    </div>
  );
});

export default DatasourcePanel;
