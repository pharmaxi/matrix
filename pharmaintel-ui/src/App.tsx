import { useState, useCallback, useRef, useEffect, useMemo, lazy, Suspense } from "react";
import { API_BASE, submitQuery, pollTask, cancelTask, downloadReport, healthCheck, fetchDatasources, FALLBACK_DATASOURCES, type ReportDownloadType, type TaskStatus, type DataSourceProgress as DSProgressType, type DatasourceConfig, type DatasourcesResponse } from "./lib/api";
import { ThemeProvider, useTheme } from "./contexts/ThemeContext";
import { useQueryHistory } from "./hooks/useQueryHistory";
import DosageFormDropdown, { type DosageForm, DOSAGE_FORMS } from "./components/DosageFormDropdown";
import DrugInputWithSuggestions from "./components/DrugInputWithSuggestions";
import { type DosageFormMatchResult } from "./services/dosageFormExtractor";
import SpecificationRecommender from "./components/SpecificationRecommender";
import QueryHistoryList from "./components/QueryHistoryList";
import DownloadPanel from "./components/DownloadPanel";
import ReviewedEvidenceUpload from "./components/ReviewedEvidenceUpload";
import ProgressGrid, { type ProgressGridSource, DATASOURCE_NAMES, DATASOURCE_REGIONS, DATASOURCE_ICONS } from "./components/ProgressGrid";
import SummaryPreviewCard from "./components/SummaryPreviewCard";
import GlobalLoading from "./components/GlobalLoading";
import UserFriendlyError, { categorizeError } from "./components/UserFriendlyError";
import { type DrugMapping, drugMappings } from "./data/drugMappings";
import { type SpecificationOption } from "./data/drugSpecRecommendations";
import DrugChip from "./components/DrugChip";
import { taskSourceProgress, sourceStats, historyStatus } from "./lib/sourceProgress";
import { customInputMapping, drugQueryNames, suggestionAsMapping, type DrugSuggestion } from "./lib/drugInput";
const DatasourcePanel = lazy(() => import("./components/DatasourcePanel"));
const ResultRenderer = lazy(() => import("./components/ResultRenderer"));
const SkeletonLoader = lazy(() => import("./components/SkeletonLoader"));

type Stage = "submit" | "progress" | "result";
type ResultTab = "all" | "success" | "issues";
const APP_VERSION = (import.meta.env.VITE_APP_VERSION || "").trim() || "0.5.0";
const BUILD_LABEL = (import.meta.env.VITE_BUILD_LABEL || "").trim();

// Configuration and older task progress use these equivalent source IDs. Keep
// the backend progress object intact; use aliases only to bind it to the request.
const SOURCE_SELECTION_IDS: Record<string, string> = {
  fda_drugs: 'fda', fda_guidance: 'fda_guid', cde: 'cde_trials', cde_consistency: 'cde_yzxpj',
};
const selectionSourceId = (id: string) => SOURCE_SELECTION_IDS[id] || id;

interface FormErrors {
  drugName?: string;
  dosageForm?: string;
  datasources?: string;
}

function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();
  return (
    <button
      onClick={toggleTheme}
      className="p-2 rounded hover:bg-white/10 transition-colors"
      title={theme === "light" ? "切换到深色模式" : "切换到浅色模式"}
    >
      {theme === "light" ? (
        <svg className="w-5 h-5 text-white/80" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" />
        </svg>
      ) : (
        <svg className="w-5 h-5 text-amber-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z" />
        </svg>
      )}
    </button>
  );
}

function AppContent() {
  const [stage, setStage] = useState<Stage>("submit");
  const [drugInput, setDrugInput] = useState("");
  const [selectedDrug, setSelectedDrug] = useState<DrugMapping | null>(null);
  const [taskId, setTaskId] = useState<string | null>(null);
  const [task, setTask] = useState<TaskStatus | null>(null);
  const [serverOk, setServerOk] = useState<boolean | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // 新增：全局Loading和Error组件的状态
  const [showGlobalLoading, setShowGlobalLoading] = useState(false);
  const [loadingStage, setLoadingStage] = useState<'submitting' | 'querying' | 'processing' | 'generating' | 'downloading'>('submitting');
  const [structuredError, setStructuredError] = useState<Error | string | null>(null);

  const [selectedDosageForm, setSelectedDosageForm] = useState<DosageForm | null>(null);
  const [selectedSpec, setSelectedSpec] = useState<SpecificationOption | null>(null);
  const [specificationInput, setSpecificationInput] = useState("");
  const [cancelling, setCancelling] = useState(false);
  const [pollKey, setPollKey] = useState(0);
  const submittingRef = useRef(false);
  const lastDownloadTypeRef = useRef<ReportDownloadType>("docx");
  const [queryStartTime, setQueryStartTime] = useState<number | null>(null);
  const [dataSourceStatuses, setDataSourceStatuses] = useState<Array<{
    id: string; name: string; icon?: string;
    status: string; message?: string; elapsed?: number;
  }>>([]);
  const [expandedCardId, setExpandedCardId] = useState<string | null>(null);
  const [availableDatasources, setAvailableDatasources] = useState<DatasourceConfig[]>([]);
  const [dsLoadError, setDsLoadError] = useState<string | null>(null);
  const [dsRetrying, setDsRetrying] = useState(false);
  const [usingFallback, setUsingFallback] = useState(false);
  const [selectedDatasources, setSelectedDatasources] = useState<string[]>([]);
  const [submittedDatasources, setSubmittedDatasources] = useState<string[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const [pendingHistoryQuery, setPendingHistoryQuery] = useState(false);
  const [formErrors, setFormErrors] = useState<FormErrors>({});
  const [resultTab, setResultTab] = useState<ResultTab>("all");
  const [expandedResultPanels, setExpandedResultPanels] = useState<Set<string>>(new Set());
  const [elapsedTime, setElapsedTime] = useState(0);
  const elapsedRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const { history, addHistory, removeHistory, clearHistory } = useQueryHistory();

  useEffect(() => {
    healthCheck().then(ok => setServerOk(ok)).catch(() => setServerOk(false));
  }, []);

  useEffect(() => {
    let cancelled = false;
    const fetchDsList = async () => {
      setDsRetrying(true);
      try {
        const data: DatasourcesResponse = await fetchDatasources();
        if (!cancelled) {
          setAvailableDatasources(data.datasources);
          setSelectedDatasources(data.datasources.filter(ds => ds.enabled).map(ds => ds.id));
          setDsLoadError(null);
          setUsingFallback(false);
        }
      } catch (err) {
        if (cancelled) return;
        const errMsg = err instanceof Error ? err.message : String(err);
        setDsLoadError(errMsg);
      } finally {
        if (!cancelled) setDsRetrying(false);
      }
    };
    fetchDsList();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    document.title = stage === "submit"
      ? "PharmaIntel - 智能药品查询"
      : stage === "progress"
        ? `PharmaIntel - 查询中... (${drugInput.trim()})`
        : `PharmaIntel - ${task?.result?.drug_name || "查询结果"}`;
  }, [stage, drugInput, task?.result?.drug_name]);

  useEffect(() => {
    if (stage !== "progress" || !queryStartTime) return;
    elapsedRef.current = setInterval(() => {
      setElapsedTime(Math.floor((Date.now() - queryStartTime) / 1000));
    }, 1000);
    return () => {
      if (elapsedRef.current) clearInterval(elapsedRef.current);
    };
  }, [stage, queryStartTime]);

  const handleRetryDatasources = useCallback(async () => {
    setDsLoadError(null);
    setUsingFallback(false);
    setDsRetrying(true);
    try {
      const data: DatasourcesResponse = await fetchDatasources();
      setAvailableDatasources(data.datasources);
      setSelectedDatasources(data.datasources.filter(ds => ds.enabled).map(ds => ds.id));
      setDsLoadError(null);
    } catch (error) {
      const errMsg = error instanceof Error ? error.message : String(error);
      setDsLoadError(errMsg);
    } finally {
      setDsRetrying(false);
    }
  }, []);

  const handleUseFallback = useCallback(() => {
    setAvailableDatasources(FALLBACK_DATASOURCES);
    setSelectedDatasources(FALLBACK_DATASOURCES.filter(ds => ds.enabled).map(ds => ds.id));
    setDsLoadError(null);
    setUsingFallback(true);
  }, []);

  const findIconForDatasource = useCallback((dsId: string): string => {
    const ds = availableDatasources.find(d => d.id === dsId);
    return ds?.icon || '📊';
  }, [availableDatasources]);

  const handleCardToggle = useCallback((cardId: string) => {
    setExpandedCardId(prev => (prev === cardId ? null : cardId));
  }, []);

  const getDatasourceIcon = useCallback((dsId: string): React.ReactNode => {
    return DATASOURCE_ICONS[dsId] || findIconForDatasource(dsId);
  }, [findIconForDatasource]);

  const getDatasourceName = useCallback((id: string, fallback: string) => {
    return DATASOURCE_NAMES[id] || availableDatasources.find(source => source.id === id)?.name || fallback;
  }, [availableDatasources]);

  const convertToProgressGridSources = useCallback((): ProgressGridSource[] => {
    return dataSourceStatuses.map(ds => ({
      id: ds.id,
      name: getDatasourceName(ds.id, ds.name),
      region: DATASOURCE_REGIONS[ds.id],
      icon: getDatasourceIcon(ds.id),
      status: ds.status as ProgressGridSource["status"],
      message: ds.message || '',
      duration: ds.elapsed,
    }));
  }, [dataSourceStatuses, getDatasourceIcon, getDatasourceName]);

  const toggleDatasource = useCallback((dsId: string) => {
    setSelectedDatasources(prev =>
      prev.includes(dsId) ? prev.filter(id => id !== dsId) : [...prev, dsId]
    );
  }, []);

  const selectAllDatasources = useCallback(() => {
    setSelectedDatasources(availableDatasources.filter(ds => ds.enabled).map(ds => ds.id));
  }, [availableDatasources]);

  const deselectAllDatasources = useCallback(() => {
    setSelectedDatasources([]);
  }, []);

  const validateForm = useCallback((): boolean => {
    const errors: FormErrors = {};
    if (drugInput.trim().length < 2) {
      errors.drugName = "请输入或选择一个有效的药品名称（至少2个字符）";
    }
    if (!selectedDosageForm) {
      errors.dosageForm = "请选择药品剂型";
    }
    if (selectedDatasources.length === 0) {
      errors.datasources = "请至少选择一个数据源";
    }
    setFormErrors(errors);
    return Object.keys(errors).length === 0;
  }, [drugInput, selectedDosageForm, selectedDatasources.length]);

  const handleSubmit = useCallback(async () => {
    if (submittingRef.current || loading || stage === "progress" || !validateForm()) return;
    submittingRef.current = true;
    const { drugName, drugNameCn } = drugQueryNames(drugInput, selectedDrug);
    const sourceIds = [...new Set(selectedDatasources)];
    setSubmittedDatasources(sourceIds);
    setError(null);
    setStructuredError(null);
    setLoading(true);

    // 显示全局Loading（新功能）
    setShowGlobalLoading(true);
    setLoadingStage('submitting');

    setTask(null);
    setTaskId(null);
    setQueryStartTime(Date.now());
    setElapsedTime(0);

    const initialStatuses = sourceIds.map(id => ({
      id,
      name: availableDatasources.find(ds => ds.id === id)?.name || id,
      icon: availableDatasources.find(ds => ds.id === id)?.icon,
      status: "pending" as const,
      message: "初始化中...",
    }));
    setDataSourceStatuses(initialStatuses);

    try {
      const { task_id } = await submitQuery(drugName, sourceIds, drugNameCn, {
        dosage_form: selectedDosageForm!.name,
        specification: selectedSpec?.specZh || specificationInput.trim() || undefined,
      });
      setTaskId(task_id);
      setStage("progress");
      setShowGlobalLoading(false);
      setLoadingStage('querying');  // 切换到查询阶段
    } catch (e: unknown) {
      const errorMessage = e instanceof Error ? e.message : "提交失败";
      setError(errorMessage);
      setStructuredError(e instanceof Error ? e : new Error(String(e)));
      setLoading(false);
      setShowGlobalLoading(false);  // 隐藏Loading
    } finally {
      submittingRef.current = false;
    }
  }, [stage, drugInput, selectedDrug, selectedDosageForm, selectedSpec, specificationInput, selectedDatasources, availableDatasources, validateForm, loading]);

  useEffect(() => {
    if (pendingHistoryQuery && !showHistory && stage === 'submit' && !loading) {
      setPendingHistoryQuery(false);
      void handleSubmit();
    }
  }, [pendingHistoryQuery, showHistory, stage, loading, handleSubmit]);

  const handleCancel = useCallback(async () => {
    if (!taskId || cancelling) return;
    setCancelling(true);
    try {
      const response = await cancelTask(taskId);
      if (response.status === "CANCELLED") {
        setTaskId(null);
        setTask(null);
        setLoading(false);
        setShowGlobalLoading(false);
        setStage("submit");
        setError(null);
        setStructuredError(null);
      } else {
        setPollKey(key => key + 1);
      }
    } catch (err) {
      setStructuredError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setCancelling(false);
    }
  }, [taskId, cancelling]);

  const handleReset = useCallback(() => {
    setDrugInput("");
    setSelectedDrug(null);
    setSelectedDosageForm(null);
    setSelectedSpec(null);
    setSpecificationInput("");
    setTask(null);
    setTaskId(null);
    setLoading(false);
    setError(null);
    setStructuredError(null);
    setShowGlobalLoading(false);
    setDataSourceStatuses([]);
    setSubmittedDatasources([]);
    setQueryStartTime(null);
    setElapsedTime(0);
    setFormErrors({});
    setResultTab("all");
    setExpandedResultPanels(new Set());
    setStage("submit");
  }, []);

  const handleQuickDownload = useCallback(async (type: ReportDownloadType) => {
    if (!task?.result) return;
    lastDownloadTypeRef.current = type;
    try {
      const blob = await downloadReport(task.result.task_id, type);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${task.result.drug_name}_report.${type === "sources" ? "zip" : type === "docx" ? "docx" : "md"}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setStructuredError(err instanceof Error ? err : new Error(String(err)));
    }
  }, [task?.result]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing || e.keyCode === 229) return;
      if (e.key === "Enter" && stage === "submit" && !showHistory && e.target instanceof HTMLInputElement) {
        e.preventDefault();
        void handleSubmit();
      }
      if (e.key === "Escape") {
        if (showHistory) setShowHistory(false);
        else if (stage === "progress") void handleCancel();
        else if (stage === "result") handleReset();
      }
      if ((e.ctrlKey || e.metaKey) && e.key === "d" && stage === "result") {
        e.preventDefault();
        void handleQuickDownload("standard");
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [stage, showHistory, handleSubmit, handleCancel, handleReset, handleQuickDownload]);

  const handleDrugSelect = (drug: DrugSuggestion) => {
    setSelectedDrug(suggestionAsMapping(drug));
    setSelectedSpec(null);
    setSpecificationInput("");
    if (formErrors.drugName) {
      setFormErrors(prev => ({ ...prev, drugName: undefined }));
    }
  };

  const handleDosageFormDetected = useCallback((result: DosageFormMatchResult) => {
    // Text detection may suggest a form, but an explicit current choice wins.
    if (selectedDosageForm) return;
    setSelectedDosageForm(result.dosageForm);
    setSelectedSpec(null);
    setSpecificationInput("");
    if (formErrors.dosageForm) {
      setFormErrors(prev => ({ ...prev, dosageForm: undefined }));
    }
  }, [formErrors.dosageForm, selectedDosageForm]);

  useEffect(() => {
    if (!taskId || stage !== "progress") return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const controller = new AbortController();
    const poll = async () => {
      try {
        const t = await pollTask(taskId, controller.signal);
        if (stopped || t.task_id !== taskId) return;
        setTask(t);
        const backendSources = taskSourceProgress(t);
        const resolvedSources: DSProgressType[] = submittedDatasources.length > 0
          ? submittedDatasources.map(id => {
              const reported = backendSources.find(source => selectionSourceId(source.id) === selectionSourceId(id));
              return reported ?? {
                id,
                name: availableDatasources.find(ds => ds.id === id)?.name || id,
                status: 'pending', message: '等待本任务数据源状态',
              };
            })
          : backendSources;
        if (resolvedSources.length > 0) {
          setDataSourceStatuses(resolvedSources.map((src: DSProgressType) => ({
            id: src.id,
            name: src.name,
            icon: findIconForDatasource(src.id),
            status: src.status,
            message: src.message || '',
            elapsed: src.elapsed,
          })));
        }
        if (t.done || t.status === "ERROR" || t.status === "CANCELLED") {
          setLoading(false);
          setShowGlobalLoading(false);  // 隐藏全局Loading
          setElapsedTime(t.result?.total_time ?? Math.floor((Date.now() - (queryStartTime || Date.now())) / 1000));
          if (t.status === "DONE" && t.result) {
            addHistory({
              drug_name: t.result.drug_name || drugInput.trim(),
              dosage_form: selectedDosageForm?.name || "",
              task_id: taskId,
              status: historyStatus(t.status, resolvedSources),
              summary: resolvedSources.some(source => source.status === "partial") ? `${t.message}；部分获取，覆盖仍有缺口` : t.message,
              source_statuses: resolvedSources.map(source => ({ id: source.id, status: source.status })),
            });
            setStage("result");
          } else {
            if (t.status !== "CANCELLED") {
              const msg = t.message || "查询完成但未返回结果";
              setError(msg);
              setStructuredError(new Error(msg));
            }
            setTaskId(null);
            setStage("submit");
          }
          return;
        }
        timer = setTimeout(poll, 1000);
      } catch (err) {
        if (stopped) return;
        const errorMessage = err instanceof Error ? err.message : '查询过程中出现网络错误，请稍后重试';
        setError(errorMessage);
        setStructuredError(err instanceof Error ? err : new Error(String(err)));
        setLoading(false);
        setShowGlobalLoading(false);  // 隐藏Loading
      }
    };
    void poll();
    return () => { stopped = true; clearTimeout(timer); controller.abort(); };
  }, [taskId, stage, pollKey, submittedDatasources, availableDatasources, drugInput, selectedDosageForm, addHistory, findIconForDatasource, queryStartTime]);

  useEffect(() => {
    if (task?.status === "RUNNING" && task.message) {
      if (task.message.includes("AI") || task.message.includes("LLM")) {
        setLoadingStage('processing');
      } else if (task.message.includes("Word") || task.message.includes("报告")) {
        setLoadingStage('generating');
      } else {
        setLoadingStage('querying');
      }
    }
  }, [task?.status, task?.message]);

  const progressMessage = task?.status === "RUNNING"
    ? (task.message.includes("AI") || task.message.includes("LLM") ? "⏳ AI 整理中..."
      : task.message.includes("Word") || task.message.includes("报告") ? "⏳ 生成报告中..."
      : "⏳ 查询数据源中...")
    : null;

  const stats = useMemo(() => sourceStats(dataSourceStatuses), [dataSourceStatuses]);


  const formatTime = (seconds: number): string => {
    if (seconds < 60) return `${seconds}s`;
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return `${m}m${s}s`;
  };

  const toggleResultPanel = (id: string) => {
    setExpandedResultPanels(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  };

  const filteredSourcesForTab = useMemo(() => {
    if (resultTab === "all") return dataSourceStatuses;
    if (resultTab === "success") return dataSourceStatuses.filter(s => s.status === "success");
    return dataSourceStatuses.filter(s => s.status === "partial" || s.status === "error" || s.status === "not_found");
  }, [dataSourceStatuses, resultTab]);

  return (
    <div className="min-h-screen bg-background flex flex-col">
      {/* 全局Loading覆盖层（新功能） */}
      {showGlobalLoading && (
        <GlobalLoading
          stage={loadingStage}
          progress={stats.percentage}
          elapsedTime={elapsedTime}
          estimatedRemaining={stats.total > 0 && stats.completed < stats.total ? Math.max(0, (stats.total - stats.completed) * 5) : undefined}
          dataSourceStatuses={dataSourceStatuses.map(ds => ({
            name: ds.name,
            status: ds.status,
            message: ds.message
          }))}
        />
      )}

      {/* 用户友好的错误提示（新功能） */}
      {structuredError && !showGlobalLoading && (
        <div className="fixed top-20 left-1/2 -translate-x-1/2 z-50 w-full max-w-lg px-4">
          <UserFriendlyError
            error={structuredError}
            category={categorizeError(structuredError instanceof Error ? structuredError : new Error(String(structuredError)))}
            onRetry={() => {
              setStructuredError(null);
              setError(null);
              if (stage === "progress") setPollKey(key => key + 1);
              else if (stage === "result") void handleQuickDownload(lastDownloadTypeRef.current);
              else void handleSubmit();
            }}
            onDismiss={() => {
              setStructuredError(null);
              setError(null);
            }}
            showDetails={true}
          />
        </div>
      )}
      {/* ===== Header ===== */}
      <header className="sticky top-0 z-40 h-[60px] bg-primary flex-shrink-0 shadow-md">
        <div className="max-w-content mx-auto h-full px-4 sm:px-6 flex items-center justify-between">
          <div className="flex items-center gap-3 sm:gap-4">
            <div className="flex items-center gap-2 sm:gap-3">
              <div className="w-8 h-8 bg-white/20 rounded flex items-center justify-center flex-shrink-0">
                <svg className="w-5 h-5 text-white" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M4 6h16M4 12h16M4 18h16" />
                  <circle cx="8" cy="6" r="2" fill="currentColor" />
                  <circle cx="16" cy="12" r="2" fill="currentColor" />
                  <circle cx="12" cy="18" r="2" fill="currentColor" />
                </svg>
              </div>
              <div className="hidden sm:block">
                <h1 className="text-base sm:text-lg font-bold text-white tracking-tight leading-tight">
                  🧪 PharmaIntel
                </h1>
                <p className="text-[9px] sm:text-[10px] text-white/60 tracking-wide hidden md:block">智能药品情报平台</p>
              </div>
            </div>
            {stage !== "submit" && (
              <div className="flex items-center gap-2 ml-2 pl-4 border-l border-white/20 [&_.text-foreground]:text-white [&_.text-muted-foreground]:text-white/70">
                {selectedDrug ? <DrugChip drug={selectedDrug} /> : <span className="font-semibold text-foreground">{drugInput.trim()}</span>}
                {selectedDosageForm && (
                  <span className="badge bg-white/15 text-white border-white/20 text-[10px] sm:text-xs hidden sm:inline-flex">
                    {selectedDosageForm.name}
                  </span>
                )}
              </div>
            )}
          </div>
          <div className="flex items-center gap-2 sm:gap-4">
            <a href={`${API_BASE}/library`} target="_blank" rel="noopener noreferrer" className="text-sm text-white underline underline-offset-4">临床资料库</a>
            <ThemeToggle />
            <div className="hidden sm:flex items-center gap-2 px-2 py-1 rounded bg-white/10">
              {serverOk === true && (
                <>
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  <span className="text-xs text-white/80">已连接</span>
                </>
              )}
              {serverOk === false && (
                <>
                  <span className="w-1.5 h-1.5 rounded-full bg-red-400" />
                  <span className="text-xs text-white/80">未连接</span>
                </>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* ===== Main Content ===== */}
      <main className="flex-1 max-w-content mx-auto px-4 sm:px-6 py-6 sm:py-8 w-full">
        {/* Data source error banner */}
        {dsLoadError && (
          <div className="max-w-2xl mx-auto mb-6 animate-slideUp">
            <div className="card border-destructive/30 bg-destructive/5 p-5">
              <div className="flex items-start gap-3">
                <div className="flex-shrink-0 w-10 h-10 rounded-full bg-destructive/10 flex items-center justify-center">
                  <svg className="w-5 h-5 text-destructive" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L4.082 16.5c-.77.833.192 2.5 1.732 2.5z" />
                  </svg>
                </div>
                <div className="flex-1 min-w-0">
                  <h3 className="text-sm font-semibold text-foreground">数据源配置加载失败</h3>
                  <p className="text-xs text-muted-foreground mt-1 break-all">{dsLoadError}</p>
                  <div className="flex flex-wrap gap-2 mt-3">
                    <button onClick={handleRetryDatasources} disabled={dsRetrying} className="btn btn-primary text-xs py-1.5 px-3">
                      {dsRetrying ? "重试中..." : "重新加载"}
                    </button>
                    <button onClick={handleUseFallback} className="btn text-xs py-1.5 px-3 border-border hover:bg-muted">
                      使用默认数据源（降级模式）
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {usingFallback && (
          <div className="max-w-2xl mx-auto mb-4 animate-fadeIn">
            <div className="card border-amber-500/30 bg-amber-500/5 p-3 flex items-center gap-2">
              <span className="text-amber-500 text-sm">⚠️</span>
              <span className="text-xs text-amber-700 dark:text-amber-400">
                当前运行在降级模式，数据源列表为预设默认值。
              </span>
              <button onClick={handleRetryDatasources} className="text-xs text-amber-600 dark:text-amber-400 underline ml-auto hover:no-underline">
                尝试恢复
              </button>
            </div>
          </div>
        )}

        {/* ==================== STAGE 1: Submit ==================== */}
        <div
          className={`transition-all duration-300 ease-out ${stage === "submit" ? "opacity-100 translate-y-0" : "hidden"}`}
          aria-hidden={stage !== "submit"}
        >
          {!showHistory ? (
            <div className="max-w-[800px] mx-auto space-y-6 animate-fadeIn">
              {/* Title */}
              <div className="text-center mb-8">
                <h2 className="text-3xl sm:text-4xl font-bold text-foreground mb-3">
                  🧪 PharmaIntel 智能药品查询
                </h2>
                <p className="text-base sm:text-lg text-muted-foreground max-w-lg mx-auto">
                  输入药品名称，一键查询 FDA · EMA · CDE · NMPA 等全球权威数据源
                </p>
              </div>

              <ReviewedEvidenceUpload />

              {/* Search Card */}
              <div className="card p-6 sm:p-10 shadow-md animate-slideUp">
                <div className="space-y-6">
                  {/* Drug Name Input */}
                  <div className="animate-slideUp stagger-1">
                    <label className="flex items-center gap-2 text-base font-semibold text-foreground mb-2.5">
                      <svg className="w-5 h-5 text-primary" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
                      </svg>
                      药品名称
                      <span className="text-destructive">*</span>
                    </label>
                    <DrugInputWithSuggestions
                      value={drugInput}
                      onChange={(value, drug) => {
                        setDrugInput(value);
                        setSelectedDrug(drug ? suggestionAsMapping(drug) : null);
                        if (drug || selectedDrug) {
                          setSelectedSpec(null);
                          setSpecificationInput("");
                        }
                        if (formErrors.drugName) setFormErrors(prev => ({ ...prev, drugName: undefined }));
                      }}
                      onDrugSelect={handleDrugSelect}
                      onDosageFormDetected={handleDosageFormDetected}
                      placeholder="请输入药品名称（支持中英文，如：奥美拉唑/metformin）"
                    />
                    <p className="text-sm text-muted-foreground mt-2">可直接输入中英文药名；无需选择建议</p>
                    {formErrors.drugName && (
                      <p className="text-sm text-destructive mt-2 flex items-center gap-1.5 animate-scaleIn">
                        <svg className="w-4 h-4 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                        {formErrors.drugName}
                      </p>
                    )}
                    {selectedDrug && (
                      <div className="mt-2.5 flex items-center gap-3 text-base animate-fadeIn">
                        <div className="flex items-center gap-2 text-success">
                          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                          </svg>
                          <span className="font-medium">已选择</span>
                        </div>
                        <span className="text-foreground font-medium">
                          {[selectedDrug.nameZh, selectedDrug.nameEn].filter(Boolean).join(' / ')}
                        </span>
                        <span className="badge badge-info text-[10px]">{selectedDrug.category}</span>
                      </div>
                    )}
                  </div>

                  {/* Dosage Form & Specification */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 animate-slideUp stagger-2">
                    <div>
                      <label className="flex items-center gap-2 text-sm font-medium text-foreground mb-2">
                        剂型
                        <span className="text-destructive">*</span>
                      </label>
                      <DosageFormDropdown
                        value={selectedDosageForm}
                        onChange={(df) => {
                          setSelectedDosageForm(df);
                          setSelectedSpec(null);
                          setSpecificationInput("");
                          if (formErrors.dosageForm) setFormErrors(prev => ({ ...prev, dosageForm: undefined }));
                        }}
                        onClear={() => {
                          setSelectedDosageForm(null);
                          setSelectedSpec(null);
                          setSpecificationInput("");
                        }}
                      />
                      {formErrors.dosageForm && (
                        <p className="text-xs text-destructive mt-1.5 flex items-center gap-1 animate-scaleIn">
                          <svg className="w-3.5 h-3.5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                            <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                          </svg>
                          {formErrors.dosageForm}
                        </p>
                      )}
                    </div>
                    <div>
                      <label className="flex items-center gap-2 text-sm font-medium text-foreground mb-2">
                        规格
                        <span className="text-xs font-normal text-muted-foreground">（智能推荐）</span>
                      </label>
                      <SpecificationRecommender
                        drug={selectedDrug ?? customInputMapping(drugInput)}
                        dosageForm={selectedDosageForm?.code || ''}
                        value={selectedSpec ? `${selectedSpec.specZh} (${selectedSpec.specEn})` : specificationInput}
                        onChange={(value, spec) => {
                          setSpecificationInput(value);
                          setSelectedSpec(spec);
                        }}
                      />
                    </div>
                  </div>

                  {/* Datasource Selection */}
                  <div className="animate-slideUp stagger-3">
                    <div className="flex items-center justify-between mb-3.5">
                      <label className="flex items-center gap-2.5 text-base font-semibold text-foreground">
                        <svg className="w-5 h-5 text-primary" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
                        </svg>
                        选择数据源
                        <span className="text-sm font-normal text-muted-foreground">(默认全选)</span>
                      </label>
                      <div className="flex gap-2.5">
                        <button onClick={selectAllDatasources} className="text-sm font-semibold text-primary hover:underline">全选</button>
                        <span className="text-border">|</span>
                        <button onClick={deselectAllDatasources} className="text-sm font-semibold text-primary hover:underline">清空</button>
                      </div>
                    </div>
                    {formErrors.datasources && (
                      <p className="text-sm text-destructive mb-2.5 flex items-center gap-1.5 animate-scaleIn">
                        <svg className="w-4 h-4 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                        {formErrors.datasources}
                      </p>
                    )}
                    <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-2">
                      {availableDatasources.map(ds => {
                        const isSelected = selectedDatasources.includes(ds.id);

                        return (
                          <label
                            key={ds.id}
                            title={ds.name}
                            className={`datasource-item ${isSelected ? 'selected' : ''}`}
                          >
                            <input
                              type="checkbox"
                              checked={isSelected}
                              disabled={!ds.enabled}
                              onChange={() => toggleDatasource(ds.id)}
                              className="sr-only"
                            />
                            <span className="ds-icon">
                              {ds.icon}
                            </span>
                            <div className="flex-1 min-w-0">
                              <div className="ds-name">
                                {ds.name}
                              </div>
                              <div className="ds-desc">
                                {ds.name_en !== ds.name ? ds.name_en : DATASOURCE_REGIONS[ds.id] || ''}
                              </div>
                            </div>
                            {isSelected && (
                              <div className="ds-check">
                                <svg className="w-2.5 h-2.5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}>
                                  <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                                </svg>
                              </div>
                            )}
                          </label>
                        );
                      })}
                    </div>
                  </div>

                  {/* Action Buttons */}
                  <div className="flex flex-col sm:flex-row gap-3 pt-2 animate-slideUp stagger-4">
                    <button
                      onClick={handleSubmit}
                      disabled={loading}
                      className="btn btn-primary w-full sm:w-auto text-base h-12 px-8 font-semibold gap-2 active:scale-[0.98]"
                    >
                      {loading ? (
                        <>
                          <svg className="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" className="opacity-25"/><path fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/></svg>
                          提交中...
                        </>
                      ) : (
                        <>
                          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                            <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
                          </svg>
                          开始查询
                        </>
                      )}
                    </button>
                    <button
                      onClick={() => setShowHistory(!showHistory)}
                      className="btn btn-secondary w-full sm:w-auto gap-2"
                    >
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                      </svg>
                      📜 查询历史
                    </button>
                  </div>

                  {error && (
                    <div className="flex items-center gap-2 text-sm text-destructive bg-destructive/10 px-4 py-3 rounded animate-scaleIn">
                      <svg className="w-4 h-4 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                      </svg>
                      {error}
                    </div>
                  )}
                </div>
              </div>

              <p className="text-center text-sm text-muted-foreground animate-fadeIn pt-3">
                数据来源：FDA / EMA / PMDA / CDE / NMPA / PubMed 等 · 仅供信息汇总，不构成医疗建议
              </p>
            </div>
          ) : (
            /* History Panel */
            <div className="max-w-3xl mx-auto animate-fadeIn">
              <div className="flex items-center gap-3 mb-4">
                <button
                  onClick={() => setShowHistory(false)}
                  className="btn btn-ghost h-8 gap-1"
                >
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
                  </svg>
                  返回
                </button>
                <h2 className="text-xl font-bold text-foreground">📜 查询历史</h2>
              </div>
              <QueryHistoryList
                history={history}
                onReQuery={(item) => {
                  const matched = drugMappings.find(
                    (d) => d.nameEn === item.drug_name || d.nameZh === item.drug_name
                  );
                  setSelectedDrug(matched ?? null);
                  setDrugInput(item.drug_name);
                  const df = DOSAGE_FORMS.find((f) => f.name === item.dosage_form);
                  setSelectedDosageForm(df ?? (item.dosage_form ? {
                    code: `custom:${item.dosage_form}`, name: item.dosage_form,
                    nameEn: '', category: 'OTHER', aliases: [], common_units: [], description: '',
                  } : null));
                  setSelectedSpec(null);
                  setSpecificationInput('');
                  setShowHistory(false);
                  setStage('submit');
                  setPendingHistoryQuery(true);
                }}
                onDelete={removeHistory}
                onClear={clearHistory}
              />
            </div>
          )}
        </div>

        {/* ==================== STAGE 2: Progress ==================== */}
        <div
          className={`transition-all duration-300 ease-out ${stage === "progress" ? "opacity-100 translate-y-0" : "hidden"}`}
          aria-hidden={stage !== "progress"}
        >
          <div className="max-w-[1100px] mx-auto space-y-4 animate-fadeIn">
            {/* Status Header */}
            <div className="card p-4 flex items-center justify-between animate-slideDown">
              <div className="flex items-center gap-3">
                <button
                  onClick={handleCancel}
                  disabled={cancelling}
                  className="btn btn-ghost h-8 gap-1 text-sm"
                  title="返回修改 (Esc)"
                >
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
                  </svg>
                  返回
                </button>
                <div className="h-5 w-px bg-border" />
                {selectedDrug ? <DrugChip drug={selectedDrug} /> : <span className="font-semibold text-foreground">{drugInput.trim()}</span>}
                {selectedDosageForm && (
                  <span className="badge badge-info text-xs">{selectedDosageForm.name}</span>
                )}
              </div>
              <button
                onClick={handleCancel}
                disabled={cancelling}
                className="btn btn-ghost h-8 gap-1 text-sm text-destructive hover:bg-destructive/10"
                title="取消查询 (Esc)"
              >
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
                {cancelling ? "取消中..." : "取消"}
              </button>
            </div>

            {/* Total Progress Bar */}
            <div className="card p-5 animate-slideUp" style={{ animationDelay: "100ms" }}>
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-foreground">总体进度</span>
                  <div className="flex items-center gap-3">
                    <span className="text-lg font-bold text-primary">{stats.percentage}%</span>
                    <span className="text-sm text-muted-foreground">已用 {formatTime(elapsedTime)}</span>
                  </div>
                </div>
                <div className="w-full h-3 bg-muted rounded-full overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-primary to-blue-500 rounded-full transition-all duration-700 ease-out relative"
                    style={{ width: `${stats.percentage}%` }}
                  >
                    <div className="absolute inset-0 bg-white/20 animate-pulse" />
                  </div>
                </div>
                {stats.running > 0 && (
                  <p className="text-xs text-muted-foreground">
                    💡 正在解析各国药品数据并生成报告...
                    {stats.total > 0 && stats.completed < stats.total && (
                      <> · 预估剩余 ~{Math.max(0, Math.round((stats.total - stats.completed) * 5))}s</>
                    )}
                  </p>
                )}
              </div>
            </div>

            {/* Progress Grid */}
            <ProgressGrid
              sources={convertToProgressGridSources()}
              expandedCardId={expandedCardId}
              onCardToggle={handleCardToggle}
            />

            {/* Stats Footer */}
            <div className="card p-4 animate-slideUp" style={{ animationDelay: "200ms" }}>
              <div className="flex flex-wrap items-center justify-center gap-4 sm:gap-6 text-sm">
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                  <span className="text-muted-foreground">成功:</span>
                  <strong className="text-success">{stats.success}</strong>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-600" />
                  <span className="text-muted-foreground">部分获取:</span>
                  <strong className="text-warning">{stats.partial}</strong>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-red-500" />
                  <span className="text-muted-foreground">失败:</span>
                  <strong className="text-destructive">{stats.error}</strong>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-500" />
                  <span className="text-muted-foreground">无数据:</span>
                  <strong className="text-warning">{stats.notFound}</strong>
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-blue-500 animate-pulse" />
                  <span className="text-muted-foreground">查询中:</span>
                  <strong className="text-info">{stats.running}</strong>
                </span>
                <span className="text-muted-foreground">
                  共 <strong>{stats.total}</strong> 个数据源
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* ==================== STAGE 3: Result ==================== */}
        <div
          className={`transition-all duration-300 ease-out ${stage === "result" ? "opacity-100 translate-y-0" : "hidden"}`}
          aria-hidden={stage !== "result"}
        >
          {task?.done && task.result && (
            <div className="max-w-[1200px] mx-auto space-y-4 animate-fadeIn">
              {/* Sticky Summary Banner */}
              <div className="sticky top-[60px] z-30 card p-4 sm:p-5 shadow-lg animate-slideDown">
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                  <div className="flex items-center gap-3 sm:gap-4 flex-wrap">
                    <div className="flex items-center gap-2">
                      <span className={`w-8 h-8 rounded-full flex items-center justify-center ${stats.success === stats.total && stats.total > 0 ? "bg-success/20 text-success" : "bg-warning/20 text-warning"}`}>
                        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                      </span>
                      <div>
                        <span className="font-semibold text-foreground text-sm sm:text-base">{stats.partial > 0 ? "查询已结束，部分获取" : stats.error > 0 || stats.notFound > 0 || !stats.total ? "查询已结束，覆盖待核" : "查询完成"}</span>
                        <span className="text-muted-foreground text-xs sm:text-sm ml-2">
                          用时: {formatTime(elapsedTime)}
                        </span>
                      </div>
                    </div>
                    <span className="text-xs text-muted-foreground">本次处理 {stats.total} 个所选来源</span>
                  </div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <button
                      onClick={handleSubmit}
                      className="btn btn-secondary text-xs h-8 gap-1"
                      title="重新查询"
                    >
                      <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                      </svg>
                      重查
                    </button>
                    <DownloadPanel
                      taskId={task.result.task_id}
                      drugName={task.result.drug_name}
                      hasLlmReport={!!task.result.report_text && task.result.llm_status.startsWith("完成")}
                      onDownloadStart={(type) => { lastDownloadTypeRef.current = type as ReportDownloadType; }}
                      onError={(err) => setStructuredError(err)}
                    />
                    <button
                      onClick={handleReset}
                      className="btn btn-ghost text-xs h-8 gap-1"
                      title="返回首页"
                    >
                      <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" />
                      </svg>
                      首页
                    </button>
                  </div>
                </div>
              </div>

              {/* Result Tabs */}
              <div className="card p-1 flex sm:inline-flex flex-wrap gap-1 rounded-lg bg-muted/30">
                {([
                  { key: "all" as const, label: "全部结果", count: dataSourceStatuses.length },
                  { key: "success" as const, label: "✅ 成功", count: stats.success },
                  { key: "issues" as const, label: "⚠ 覆盖缺口 / 错误", count: stats.partial + stats.error + stats.notFound },
                ]).map(tab => (
                  <button
                    key={tab.key}
                    onClick={() => setResultTab(tab.key)}
                    aria-pressed={resultTab === tab.key}
                    className={`px-4 py-2 rounded-md text-sm font-medium transition-all duration-150 ${
                      resultTab === tab.key
                        ? "bg-card text-foreground shadow-sm"
                        : "text-muted-foreground hover:text-foreground hover:bg-muted/50"
                    }`}
                  >
                    {tab.label}
                    {tab.count > 0 && (
                      <span className={`ml-1.5 text-xs px-1.5 py-0.5 rounded-full ${
                        tab.key === "success" ? "bg-success/15 text-success" :
                        tab.key === "issues" ? "bg-destructive/15 text-destructive" :
                        "bg-muted-foreground/15 text-muted-foreground"
                      }`}>
                        {tab.count}
                      </span>
                    )}
                  </button>
                ))}
              </div>

              <div className="card p-4 text-sm text-muted-foreground space-y-1" role="status">
                <p>{task.result.report_bridge?.message || "未提供受控证据包；当前结果仅为来源汇总，十四章证据报告尚未贯通。"}</p>
                <p>翻译状态：{typeof task.result.translation_audit?.status === "string" ? task.result.translation_audit.status : "未提供复核记录"}</p>
              </div>

              {/* Summary Preview */}
              <SummaryPreviewCard
                drugName={{
                  cn: selectedDrug?.nameZh || task.result.drug_name,
                  en: String((task.result.data?.fda as Record<string, unknown>)?.generic_name || selectedDrug?.nameEn || task.result.drug_name),
                  inn: String((task.result.data?.fda as Record<string, unknown>)?.generic_name || selectedDrug?.nameEn || ""),
                }}
                dosageForm={String((task.result.data?.fda as Record<string, unknown>)?.dosage_form || selectedDosageForm?.name || task.result.query_context?.dosage_form || "—")}
                pkParams={{
                  // Runtime paragraphs are not per-parameter evidence with
                  // locators/conditions. Keep them in the source panels; never
                  // manufacture a global scalar or relabel a paragraph as t½.
                  t12: "",
                  bioavailability: "",
                }}
                sourceCoverage={{ covered: stats.success, partial: stats.partial, notFound: stats.notFound, errors: stats.error, total: stats.total }}
                onDownload={async () => {
                  if (!task.result) return;
                  const blob = await downloadReport(task.result.task_id, "docx");
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement("a");
                  a.href = url;
                  a.download = `${task.result.drug_name}_report.docx`;
                  a.click();
                  URL.revokeObjectURL(url);
                }}
              />

              {/* Datasource Panels */}
              <Suspense fallback={<div className="animate-pulse bg-muted rounded-lg h-64" />}>
                <div className="space-y-3">
                  {filteredSourcesForTab.length === 0 && <div className="card p-6 text-center text-sm text-muted-foreground">该分类暂无数据源结果</div>}
                  {filteredSourcesForTab.map(ds => {
                    const dsKey = ds.id;
                    return (
                      <DatasourcePanel
                        key={dsKey}
                        id={dsKey}
                        name={getDatasourceName(dsKey, ds.name)}
                        icon={getDatasourceIcon(dsKey)}
                        status={ds.status}
                        duration={ds.elapsed}
                        data={(task.result?.data as Record<string, Record<string, unknown>>)?.[dsKey]}
                        drugName={task.result?.drug_name}
                        isExpanded={expandedResultPanels.has(dsKey)}
                        onToggle={() => toggleResultPanel(dsKey)}
                      />
                    );
                  })}
                </div>
              </Suspense>

              {/* Detailed Results */}
              <div className="pt-2">
                <Suspense fallback={<div className="animate-pulse bg-muted rounded-lg h-64" />}>
                <ResultRenderer result={task.result} selectedDatasources={submittedDatasources} />
              </Suspense>
              </div>
            </div>
          )}
        </div>
      </main>

      {/* ===== Footer ===== */}
      <footer className="border-t border-border py-4 mt-auto flex-shrink-0">
        <div className="max-w-content mx-auto px-4 sm:px-6 text-center text-xs text-muted-foreground">
          PharmaIntel v{APP_VERSION}{BUILD_LABEL ? ` · ${BUILD_LABEL}` : ""} · 智能医药情报平台 · 仅供信息汇总，不构成医疗建议
        </div>
      </footer>

      {/* Mobile Bottom Nav */}
      <nav className="sm:hidden fixed bottom-0 left-0 right-0 h-[60px] bg-card border-t border-border shadow-[0_-2px_10px_rgba(0,0,0,0.08)] flex items-center justify-around z-50">
        <button
          onClick={() => { if (stage === "progress") void handleCancel(); else handleReset(); }}
          disabled={cancelling || loading}
          className={`flex flex-col items-center gap-0.5 min-w-[44px] min-h-[44px] justify-center ${stage === "submit" ? "text-primary" : "text-muted-foreground"}`}
        >
          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          <span className="text-[10px]">查询</span>
        </button>
        <button
          onClick={() => { if (taskId && !task?.done) setStage("progress"); }}
          disabled={!taskId || !!task?.done}
          className={`flex flex-col items-center gap-0.5 min-w-[44px] min-h-[44px] justify-center ${stage === "progress" ? "text-primary" : "text-muted-foreground"}`}
        >
          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
          </svg>
          <span className="text-[10px]">进度</span>
        </button>
        <button
          onClick={() => { if (task?.status === "DONE" && task.result) setStage("result"); }}
          disabled={task?.status !== "DONE" || !task.result}
          className={`flex flex-col items-center gap-0.5 min-w-[44px] min-h-[44px] justify-center ${stage === "result" ? "text-primary" : "text-muted-foreground"}`}
        >
          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
          </svg>
          <span className="text-[10px]">结果</span>
        </button>
      </nav>
    </div>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AppContent />
    </ThemeProvider>
  );
}
