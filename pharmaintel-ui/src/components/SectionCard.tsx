import { useState } from "react";
import { retrievalStatus } from "../lib/sourceProgress";

export default function SectionCard({ title, icon, children, data }: {
  title: string;
  icon?: string;
  children: React.ReactNode;
  data?: Record<string, unknown>;
}) {
  const [expanded, setExpanded] = useState(true);
  const hasData = data && Object.keys(data).length > 0;

  return (
    <div className={`card overflow-hidden transition-all duration-300 ${hasData ? '' : 'opacity-60'}`}>
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full card-header flex items-center justify-between hover:bg-muted/40 transition-colors cursor-pointer"
      >
        <div className="flex items-center gap-2">
          {icon && <span className="text-base">{icon}</span>}
          <span className="section-title font-normal text-foreground">{title}</span>
          {!hasData && <span className="text-xs text-muted-foreground">(无数据)</span>}
          {hasData && retrievalStatus(data) === "partial" && <span className="badge badge-warning">已结束 · 部分获取</span>}
        </div>
        <svg className={`w-4 h-4 text-muted-foreground transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
        </svg>
      </button>
      {expanded && (
        <div className="card-body animate-fadeIn">
          {children}
        </div>
      )}
    </div>
  );
}
