import { useState, useCallback, useRef, useEffect } from "react";
import { cn } from "../lib/utils";
import {
  Download,
  Search,
  ChevronDown,
  ChevronRight,
  AlertTriangle,
  Pill,
  Clock,
  Percent,
  CheckCircle2,
  XCircle,
  Loader2,
  Activity,
  TrendingUp,
  Timer,
  FlaskConical,
  Zap,
  Dna,
  FileText,
} from "lucide-react";

export interface SummaryPreviewCardProps {
  drugName: { cn: string; en: string; inn: string };
  dosageForm: string;
  pkParams: {
    t12: string;
    bioavailability: string;
    cmax?: string;
    auc?: string;
    tmax?: string;
    vd?: string;
    cl?: string;
    proteinBinding?: string;
    notes?: string;
  };
  sourceCoverage: { covered: number; total: number };
  qualityScore: number | null;
  isCombination?: boolean;
  components?: Array<{ cn: string; en: string }>;
  onDownload?: () => Promise<void>;
  onViewDetail?: () => void;
}

type DownloadStatus = "idle" | "loading" | "success" | "error";

function QualityScoreBadge({ score }: { score: number | null }) {
  if (score === null) return <span className="badge badge-default">数据检查分未提供</span>;
  const colorClass =
    score >= 85
      ? "bg-success/15 text-success border-success/30"
      : score >= 70
        ? "bg-warning/15 text-warning border-warning/30"
        : "bg-destructive/15 text-destructive border-destructive/30";

  const label =
    "自动检查";

  return (
    <div className={cn("inline-flex items-center gap-2 px-3 py-1.5 rounded-md border text-sm font-semibold", colorClass)}>
      <span>{score}/100</span>
      <span className="text-xs font-normal opacity-70">{label}</span>
    </div>
  );
}

function SourceProgressBar({ covered, total }: { covered: number; total: number }) {
  const ratio = total > 0 ? Math.max(0, Math.min(1, covered / total)) : 0;
  const percentage = Math.round(ratio * 100);
  const filledBlocks = Math.round(ratio * 8);
  const emptyBlocks = 8 - filledBlocks;

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="text-muted-foreground">数据源覆盖</span>
        <span className="font-medium text-foreground">{covered}/{total}</span>
      </div>
      <div className="flex items-center gap-1">
        {Array.from({ length: filledBlocks }).map((_, i) => (
          <div key={`filled-${i}`} className="w-3 h-3 rounded-sm bg-primary" />
        ))}
        {Array.from({ length: emptyBlocks }).map((_, i) => (
          <div key={`empty-${i}`} className="w-3 h-3 rounded-sm bg-muted" />
        ))}
        <span className="ml-2 text-xs text-muted-foreground">{percentage}%</span>
      </div>
    </div>
  );
}

function CombinationComponents({
  components,
}: {
  components: Array<{ cn: string; en: string }>;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="rounded-md border border-warning/30 bg-warning/5 overflow-hidden transition-all duration-200">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-2 px-3 py-2 text-sm hover:bg-warning/10 transition-colors"
      >
        <AlertTriangle className="w-4 h-4 text-warning flex-shrink-0" />
        <span className="font-medium text-warning">
          复方制剂 ({components.length}种活性成分)
        </span>
        {expanded ? (
          <ChevronDown className={cn("w-4 h-4 text-warning ml-auto transition-transform duration-200")} />
        ) : (
          <ChevronRight className={cn("w-4 h-4 text-warning ml-auto transition-transform duration-200")} />
        )}
      </button>
      <div
        className={cn(
          "overflow-hidden transition-all duration-300 ease-in-out",
          expanded ? "max-h-40 opacity-100" : "max-h-0 opacity-0"
        )}
      >
        <div className="px-3 pb-2 space-y-1">
          {components.map((comp, idx) => (
            <div
              key={idx}
              className="flex items-center gap-2 text-sm py-1 pl-6 animate-slideDown"
              style={{ animationDelay: `${idx * 50}ms` }}
            >
              <span className="text-muted-foreground text-xs select-none">
                {idx === components.length - 1 ? "└─" : "├─"}
              </span>
              <span className="text-muted-foreground">组分{idx + 1}:</span>
              <span className="font-medium text-foreground">{comp.cn}</span>
              <span className="text-muted-foreground">({comp.en})</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function DownloadButton({
  status,
  onClick,
}: {
  status: DownloadStatus;
  onClick: () => void;
}) {
  if (status === "loading") {
    return (
      <button disabled className="btn btn-primary opacity-80 cursor-wait gap-2">
        <Loader2 className="w-4 h-4 animate-spin" />
        <span>生成中...</span>
        <span className="inline-block w-16 h-1.5 bg-white/20 rounded-full overflow-hidden">
          <span className="block h-full w-2/3 bg-white/60 animate-pulse rounded-full" style={{ animationDuration: "1s" }} />
        </span>
      </button>
    );
  }
  if (status === "success") {
    return (
      <button className="btn bg-success text-white hover:bg-success/90 border-0 gap-2">
        <CheckCircle2 className="w-4 h-4" />
        已发起下载
      </button>
    );
  }
  if (status === "error") {
    return (
      <button onClick={onClick} className="btn btn-danger gap-2">
        <XCircle className="w-4 h-4" />
        重试下载
      </button>
    );
  }
  return (
    <button onClick={onClick} className="btn btn-primary gap-2">
      <Download className="w-4 h-4" />
      下载完整报告
    </button>
  );
}

interface PKParamItem {
  key: string;
  label: string;
  sublabel?: string;
  value: string | undefined;
  icon: React.ReactNode;
  unit?: string;
  highlight?: boolean;
}

function PKParamCard({ param }: { param: PKParamItem }) {
  const [expanded, setExpanded] = useState(false);
  const isLongText = param.value && param.value.length > 50;
  const displayValue = isLongText && !expanded
    ? `${param.value.slice(0, 50)}...`
    : param.value;

  if (!param.value) return null;

  return (
    <div className={cn(
      "rounded-lg border bg-muted/20 p-3 transition-all duration-200 hover:shadow-sm",
      param.highlight ? "border-primary/30 bg-primary/5" : "border-border"
    )}>
      <div className="flex items-center gap-2 mb-1.5">
        <div className={cn(
          "w-6 h-6 rounded-md flex items-center justify-center flex-shrink-0",
          param.highlight ? "bg-primary/10" : "bg-muted"
        )}>
          {param.icon}
        </div>
        <div className="flex-1 min-w-0">
          <span className={cn(
            "text-xs font-medium uppercase tracking-wide",
            param.highlight ? "text-primary" : "text-muted-foreground"
          )}>
            {param.label}
            {param.sublabel && (
              <span className="normal-case tracking-normal opacity-70 ml-1">
                ({param.sublabel})
              </span>
            )}
          </span>
        </div>
        {param.unit && (
          <span className="text-xs text-muted-foreground font-mono">
            {param.unit}
          </span>
        )}
      </div>
      <div className="flex items-start gap-1">
        <span className={cn(
          "font-bold leading-relaxed break-words",
          param.highlight ? "text-base text-primary" : "text-base text-foreground"
        )}>
          {displayValue}
        </span>
        {isLongText && (
          <button
            onClick={() => setExpanded(!expanded)}
            className="text-xs text-primary hover:text-primary/80 font-medium whitespace-nowrap flex-shrink-0 mt-0.5"
          >
            {expanded ? "收起" : "展开"}
          </button>
        )}
      </div>
    </div>
  );
}

function PKParamsGrid({ pkParams }: { pkParams: SummaryPreviewCardProps["pkParams"] }) {
  const [showNotes, setShowNotes] = useState(false);

  const params: PKParamItem[] = [
    {
      key: "cmax",
      label: "Cmax",
      sublabel: "峰浓度",
      value: pkParams.cmax,
      icon: <Activity className="w-3.5 h-3.5 text-blue-500" />,
      unit: "ng/mL",
    },
    {
      key: "auc",
      label: "AUC",
      sublabel: "药时曲线下面积",
      value: pkParams.auc,
      icon: <TrendingUp className="w-3.5 h-3.5 text-green-500" />,
    },
    {
      key: "tmax",
      label: "tmax",
      sublabel: "达峰时间",
      value: pkParams.tmax,
      icon: <Timer className="w-3.5 h-3.5 text-orange-500" />,
      unit: "h",
    },
    {
      key: "t12",
      label: "t½",
      sublabel: "消除半衰期",
      value: pkParams.t12,
      icon: <Clock className="w-3.5 h-3.5 text-purple-500" />,
      unit: "h",
    },
    {
      key: "bioavailability",
      label: "F",
      sublabel: "生物利用度",
      value: pkParams.bioavailability,
      icon: <Percent className="w-3.5 h-3.5 text-red-500" />,
      unit: "%",
      highlight: true,
    },
    {
      key: "vd",
      label: "Vd",
      sublabel: "表观分布容积",
      value: pkParams.vd,
      icon: <FlaskConical className="w-3.5 h-3.5 text-cyan-500" />,
      unit: "L/kg",
    },
    {
      key: "cl",
      label: "CL",
      sublabel: "清除率",
      value: pkParams.cl,
      icon: <Zap className="w-3.5 h-3.5 text-yellow-500" />,
      unit: "mL/min",
    },
    {
      key: "proteinBinding",
      label: "PB",
      sublabel: "血浆蛋白结合率",
      value: pkParams.proteinBinding,
      icon: <Dna className="w-3.5 h-3.5 text-pink-500" />,
      unit: "%",
    },
  ];

  const visibleParams = params.filter(p => p.value && p.value !== "—");
  const hasNotes = pkParams.notes && pkParams.notes.trim().length > 0;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h4 className="text-sm font-semibold text-foreground flex items-center gap-2">
          <Pill className="w-4 h-4 text-primary" />
          药代动力学参数 (PK)
        </h4>
        <span className="text-xs text-muted-foreground">
          {visibleParams.length} 项参数
        </span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2.5">
        {visibleParams.map(param => (
          <PKParamCard key={param.key} param={param} />
        ))}
      </div>
      {visibleParams.length === 0 && <p className="text-sm text-muted-foreground">暂无可展示的结构化 PK 参数</p>}

      {hasNotes && (
        <div className="rounded-lg border border-border bg-muted/10 p-3">
          <button
            onClick={() => setShowNotes(!showNotes)}
            className="flex items-center gap-2 w-full text-left"
          >
            <FileText className="w-4 h-4 text-muted-foreground flex-shrink-0" />
            <span className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
              备注信息
            </span>
            {showNotes ? (
              <ChevronDown className="w-3.5 h-3.5 text-muted-foreground ml-auto" />
            ) : (
              <ChevronRight className="w-3.5 h-3.5 text-muted-foreground ml-auto" />
            )}
          </button>
          {showNotes && (
            <p className="mt-2 text-sm text-foreground leading-relaxed pl-6">
              {pkParams.notes}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

export default function SummaryPreviewCard({
  drugName,
  dosageForm,
  pkParams,
  sourceCoverage,
  qualityScore,
  isCombination = false,
  components = [],
  onDownload,
  onViewDetail,
}: SummaryPreviewCardProps) {
  const [downloadStatus, setDownloadStatus] = useState<DownloadStatus>("idle");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    const current = pollRef.current;
    return () => {
      if (current) clearInterval(current);
    };
  }, []);

  const handleDownload = useCallback(async () => {
    if (!onDownload || downloadStatus === "loading") return;
    setDownloadStatus("loading");
    try {
      await onDownload();
      setDownloadStatus("success");
    } catch {
      setDownloadStatus("error");
    }
  }, [onDownload, downloadStatus]);

  return (
    <div className="card animate-fadeIn overflow-hidden">
      <div className="p-5 sm:p-6 space-y-5">
        {/* Header: Drug Name + Icon */}
        <div className="flex items-start gap-4">
          <div className="w-12 h-12 rounded-lg bg-primary/10 flex items-center justify-center flex-shrink-0">
            <Pill className="w-6 h-6 text-primary" />
          </div>
          <div className="min-w-0 flex-1">
            <h2 className="text-xl font-bold text-foreground leading-tight">
              {drugName.cn}
            </h2>
            <div className="flex flex-wrap items-center gap-2 mt-1">
              <span className="text-sm text-muted-foreground">
                {drugName.inn || drugName.en}
              </span>
              <span className="badge badge-info">{dosageForm}</span>
            </div>
          </div>
          <QualityScoreBadge score={qualityScore} />
        </div>

        {/* Combination Drug Warning */}
        {isCombination && components.length > 0 && (
          <CombinationComponents components={components} />
        )}

        {/* PK Parameters - Structured Display */}
        <PKParamsGrid pkParams={pkParams} />

        {/* Source Coverage Progress */}
        <SourceProgressBar
          covered={sourceCoverage.covered}
          total={sourceCoverage.total}
        />

        {/* Divider */}
        <div className="divider" />

        {/* Action Buttons */}
        <div className="flex flex-col sm:flex-row gap-3">
          <DownloadButton status={downloadStatus} onClick={handleDownload} />
          {onViewDetail && (
            <button onClick={onViewDetail} className="btn btn-secondary gap-2">
              <Search className="w-4 h-4" />
              在线查看详情
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
