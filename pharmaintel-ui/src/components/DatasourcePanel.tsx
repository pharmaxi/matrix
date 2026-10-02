import { memo, useState } from "react";
import ReferenceDrugTable from "./ReferenceDrugTable";
import MarkdownTableRenderer from "./MarkdownTableRenderer";
import DataRow from "./DataRow";
import { retrievalStatus } from "../lib/sourceProgress";

const DatasourcePanel = memo(({ id, name, icon, status, duration, data, isExpanded, onToggle }: {
  id: string; name: string; icon: React.ReactNode; status: string; duration?: number;
  data?: Record<string, unknown>; drugName?: string; isExpanded: boolean; onToggle: () => void;
}) => {
  status = data ? retrievalStatus({ ...data, status: data.status || status }) : status;
  const [actionMessage, setActionMessage] = useState("");
  const statusLabels: Record<string, [string, string]> = {
    partial: ["已结束 · 部分获取", "badge-warning"], success: ["成功", "badge-success"], error: ["失败", "badge-danger"],
    not_found: ["无数据", "badge-warning"], running: ["查询中", "badge-info"], pending: ["等待中", "badge-default"],
  };
  const [label, badge] = statusLabels[status] || ["状态未知", "badge-default"];
  const border = status === "success" ? "border-l-success" : status === "error" ? "border-l-destructive" : ["partial", "not_found"].includes(status) ? "border-l-warning" : "border-l-border";
  const url = [data?.source_url, data?.url, data?.openfda_url, data?.label_url, data?.psg_url, data?.doc_url, data?.epar_url].find(value => typeof value === "string" && /^https?:\/\//i.test(value)) as string | undefined;
  const serialized = JSON.stringify(data || {}, null, 2);
  const copy = async () => {
    try { await navigator.clipboard.writeText(serialized); setActionMessage("已复制"); }
    catch { setActionMessage("复制失败，请重试"); }
  };
  const exportJson = () => {
    const url = URL.createObjectURL(new Blob([serialized], { type: "application/json" }));
    const link = document.createElement("a"); link.href = url; link.download = `${id}.json`; link.click(); URL.revokeObjectURL(url);
  };
  return (
    <section className={`card overflow-hidden border-l-4 ${border}`}>
      <button type="button" onClick={onToggle} aria-expanded={isExpanded} aria-controls={`source-${id}`}
        className="w-full flex items-center justify-between gap-3 px-4 py-3 text-left hover:bg-muted/30 transition-colors">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <span aria-hidden="true">{icon}</span><span className="font-medium text-sm text-foreground break-words">{name}</span>
          <span className={`badge ${badge}`}>{label}</span>
          {duration !== undefined && <span className="text-xs text-muted-foreground">{duration.toFixed(1)}s</span>}
        </div>
        <span className="text-xs text-muted-foreground shrink-0">{isExpanded ? "收起 ▲" : "展开 ▼"}</span>
      </button>
      {isExpanded && <div id={`source-${id}`} className="px-4 pb-4 border-t border-border">
        {status === "error" && <p className="mt-3 text-sm text-destructive">{String(data?.error || data?.note || "数据源查询失败，请稍后重试")}</p>}
        {status === "not_found" && <p className="mt-3 text-sm text-warning">{String(data?.note || "该数据源未找到相关数据")}</p>}
        {data && Object.keys(data).length > 0 ? <div className="mt-3">
          {Object.entries(data).map(([key, value]) => {
            if (key === "reference_drugs" && Array.isArray(value) && value.length) return <div key={key} className="overflow-x-auto"><ReferenceDrugTable drugs={value as Record<string, unknown>[]} /></div>;
            if (key === "markdown_table" && typeof value === "string") return <MarkdownTableRenderer key={key} content={value} />;
            const text = value == null ? "—" : typeof value === "object" ? JSON.stringify(value, null, 2) : String(value);
            if (text.length > 500 || typeof value === "object" && value !== null) return <details key={key} className="py-2 border-b border-border last:border-0"><summary className="text-sm text-muted-foreground cursor-pointer">{key.replace(/_/g, " ")} · 展开内容</summary><pre className="mt-2 p-3 bg-muted/30 rounded text-xs whitespace-pre-wrap break-all max-h-80 overflow-auto">{text}</pre></details>;
            return <DataRow key={key} label={key.replace(/_/g, " ")} value={text} />;
          })}
        </div> : <p className="mt-3 text-sm text-muted-foreground">暂无详细数据</p>}
        <div className="flex flex-wrap items-center gap-2 mt-3 pt-3 border-t border-border">
          {url && <a href={url} target="_blank" rel="noopener noreferrer" className="btn btn-ghost text-xs">查看原文</a>}
          {data && Object.keys(data).length > 0 && <><button onClick={copy} className="btn btn-ghost text-xs">复制数据</button><button onClick={exportJson} className="btn btn-ghost text-xs">导出 JSON</button></>}
          <span role="status" className="text-xs text-muted-foreground">{actionMessage}</span>
        </div>
      </div>}
    </section>
  );
});
export default DatasourcePanel;
