/**
 * PharmaIntel API 客户端
 * 用于前端与 FastAPI 后端通信
 */

// VITE_API_URL is the backend origin, not an /api prefix: several endpoints
// already contain /api, while query, tasks, health and library are root paths.
// Empty defaults to the same origin through Vite/Nginx in every build mode.
export const API_BASE = (import.meta.env.VITE_API_URL || "").trim().replace(/\/+$/, "");

export async function readApiJson<T>(response: Response): Promise<T> {
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    const message = typeof detail === "string" ? detail : detail?.message || body?.message || body?.error;
    throw new Error(message || `请求失败: ${response.status}`);
  }
  if (body === null) throw new Error("服务返回了无效的 JSON 响应");
  return body as T;
}

export type ReportDownloadType = "docx" | "standard" | "llm" | "sources";
async function csrfHeaders(): Promise<Record<string, string>> {
  const token = await readApiJson<{ csrf_token: string }>(await fetch(`${API_BASE}/api/csrf-token`));
  return { "Content-Type": "application/json", "X-CSRF-Token": token.csrf_token };
}
export function getReportDownloadUrl(taskId: string, type: ReportDownloadType = "docx"): string {
  const paths = { docx: "report", standard: "report/standard", llm: "report/llm", sources: "download/sources" };
  return `${API_BASE}/tasks/${encodeURIComponent(taskId)}/${paths[type]}`;
}

/** 数据源状态类型 */
export type DataSourceStatusType = "pending" | "running" | "success" | "partial" | "error" | "not_found";

/** 错误信息分类 */
export type ErrorType = "timeout" | "connection_error" | "rate_limited" | "server_error" | "client_error" | "parse_error" | "unknown";

/** 单个数据源的实时进度信息 */
export interface DataSourceProgress {
  /** 数据源标识，如 "fda", "cde_reflisted" */
  id: string;
  /** 数据源显示名称，如 "FDA (openFDA)", "CDE 参比制剂目录" */
  name: string;
  /** 当前状态 */
  status: DataSourceStatusType;
  /** 状态描述消息，如 "查询中", "完成 (12.5s)" */
  message: string;
  /** 开始时间戳（毫秒） */
  started_at?: number;
  /** 完成时间戳（毫秒） */
  completed_at?: number;
  /** 已耗时（秒） */
  elapsed?: number;
  /** 错误详情，仅 status === "error" 时存在 */
  error_info?: {
    error_type: ErrorType;
    error_code: string | number;
    error_message: string;
    retry_after?: number;
  };
}

/** 进度统计摘要 */
export interface ProgressSummary {
  /** 总数据源数 */
  total: number;
  pending: number;
  running: number;
  success: number;
  partial: number;
  error: number;
  not_found: number;
  /** 完成百分比 0-100 */
  percentage: number;
  /** 预估剩余时间（秒） */
  estimated_remaining: number;
}

export interface TaskStatus {
  task_id: string;
  status: "PENDING" | "RUNNING" | "DONE" | "ERROR" | "CANCELLED";
  message: string;
  drug_name: string;
  done: boolean;
  result?: QueryResult;

  /** 各数据源的实时进度状态 */
  sources_progress?: DataSourceProgress[];
  /** 进度统计摘要 */
  progress_summary?: ProgressSummary;
}

/** 数据源配置信息（从 /api/datasources 获取） */
export interface DatasourceConfig {
  id: string;
  name: string;
  name_en: string;
  icon: string;
  enabled: boolean;
  timeout: number;
  order: number;
  estimated_duration: number;
}

/** /api/datasources 接口响应格式 */
export interface DatasourcesResponse {
  datasources: DatasourceConfig[];
  total: number;
  enabled_count: number;
}

/** DataSourceProgress 组件使用的 props 类型 */
export interface DataSourceStatus {
  id: string;
  name: string;
  icon?: string;
  status: DataSourceStatusType;
  message?: string;
  elapsed?: number;
}

export interface QueryResult {
  task_id: string;
  drug_name: string;
  status: string;
  message: string;
  llm_status: string;
  report_path: string;
  llm_report_path: string;
  report_text: string;
  /** 本次payload字段的待审整理起点，不是已审阅证据或医学批准。 */
  runtime_candidate_ledger?: Record<string, unknown> | null;
  translation_audit?: Record<string, unknown>;
  parsed_data?: Record<string, unknown>;
  runtime_report_binding?: { path: string; sha256: string; member: string };
  completed_at: number;
  data: {
    fda?: Record<string, unknown>;
    fda_guid?: Record<string, unknown>;
    ema?: Record<string, unknown>;
    pmda?: Record<string, unknown>;
    pubmed?: Record<string, unknown>;
    health_canada?: Record<string, unknown>;
    ich_m13a?: Record<string, unknown>;
    cde_reflisted?: Record<string, unknown>;
    cde_trials?: Record<string, unknown>;
    nmpa?: Record<string, unknown>;
    fda_review?: Record<string, unknown>;
    cde_yzxpj?: Record<string, unknown>;
    dailymed?: Record<string, unknown>;
  };

  /** 已返回的数据源数量 */
  datasource_count?: number;
  /** 总耗时（秒） */
  total_time?: number;
  quality_report?: { overall_score?: number; skipped?: boolean; error?: string };
  query_context?: QueryConditions;
  report_bridge?: { state?: string; message?: string; medical_approval?: boolean };
}

export interface Source {
  id: string;
  name: string;
  enabled: boolean;
  description: string;
  icon: string;
}

export interface SourceHealth {
  id: string;
  name: string;
  status: "healthy" | "error" | "not_configured";
  response_time?: number;
  message: string;
}

export interface SystemStats {
  tasks: {
    total: number;
    pending: number;
    running: number;
    completed: number;
  };
  storage: {
    output_dir: string;
    output_size_bytes: number;
    output_size_mb: number;
  };
  recent_drugs: Array<{
    task_id: string;
    drug_name: string;
    status: string;
    created_at: number;
  }>;
  server_time: number;
}

export interface SystemConfig {
  llm_provider?: string;
  llm_configured: boolean;
  port: number;
  host: string;
  features: {
    enable_cde: boolean;
    enable_pubmed: boolean;
    enable_ich_m13a: boolean;
    enable_nmpa: boolean;
  };
}

// 基础查询 API
export interface QueryConditions {
  dosage_form?: string;
  specification?: string;
}

export async function submitQuery(drugName: string, selectedDatasources?: string[], drugNameCn?: string, conditions?: QueryConditions): Promise<{ task_id: string }> {
  const body: Record<string, unknown> = { drug_name: drugName, sources: {} };
  if (drugNameCn) {
    body.drug_name_cn = drugNameCn;
  }
  if (selectedDatasources) {
    body.selected_datasources = selectedDatasources;
  }
  if (conditions?.dosage_form !== undefined) body.dosage_form = conditions.dosage_form;
  if (conditions?.specification !== undefined) body.specification = conditions.specification;
  const res = await fetch(`${API_BASE}/query`, {
    method: "POST",
    headers: await csrfHeaders(),
    body: JSON.stringify(body),
  });
  return readApiJson(res);
}

export async function pollTask(taskId: string, signal?: AbortSignal): Promise<TaskStatus> {
  const res = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}`, { signal });
  return readApiJson(res);
}

export async function cancelTask(taskId: string): Promise<{ task_id: string; status: TaskStatus["status"] }> {
  return readApiJson(await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}/cancel`, { method: "POST", headers: await csrfHeaders() }));
}

export async function downloadReport(taskId: string, type: ReportDownloadType = "docx"): Promise<Blob> {
  return downloadFile(getReportDownloadUrl(taskId, type));
}

export async function downloadFile(url: string): Promise<Blob> {
  const res = await fetch(url);
  if (!res.ok) await readApiJson(res);
  if (res.headers.get("content-type")?.includes("text/html")) throw new Error("下载接口返回了页面，请检查服务连接");
  return res.blob();
}

export async function healthCheck(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/health`);
    return res.ok;
  } catch {
    return false;
  }
}

// 管理 API
export async function getSources(): Promise<{ sources: Source[] }> {
  const res = await fetch(`${API_BASE}/api/sources`);
  if (!res.ok) throw new Error(`获取数据源失败: ${res.status}`);
  return res.json();
}

export async function fetchDatasources(retries: number = 2): Promise<DatasourcesResponse> {
  const delays = [1000, 2000];
  let lastError: Error | null = null;

  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const res = await fetch(`${API_BASE}/api/datasources`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(
          body?.detail?.message || `获取数据源配置失败: ${res.status}`
        );
      }
      return await res.json();
    } catch (err) {
      lastError = err instanceof Error ? err : new Error(String(err));
      if (attempt < retries) {
        const delay = delays[attempt] || 2000;
        console.warn(`[api] fetchDatasources 第${attempt + 1}次失败，${delay}ms后重试...`, lastError.message);
        await new Promise(resolve => setTimeout(resolve, delay));
      }
    }
  }

  throw lastError || new Error("获取数据源配置失败：已达到最大重试次数");
}

/** 硬编码的降级数据源列表（当 API 持续不可用时使用） */
export const FALLBACK_DATASOURCES: DatasourceConfig[] = [
  { id: "fda", name: "FDA 药品信息", name_en: "FDA Drugs", icon: "🇺🇸", enabled: true, timeout: 30, order: 1, estimated_duration: 30 },
  { id: "fda_guid", name: "FDA BE 指南(PSG)", name_en: "FDA PSG", icon: "📋", enabled: true, timeout: 45, order: 2, estimated_duration: 45 },
  { id: "ema", name: "EMA 欧洲药品管理局", name_en: "EMA", icon: "🇪🇺", enabled: true, timeout: 40, order: 3, estimated_duration: 40 },
  { id: "ich_m13a", name: "ICH M13A 低风险豁免", name_en: "ICH M13A", icon: "🏆", enabled: true, timeout: 20, order: 4, estimated_duration: 20 },
  { id: "pubmed", name: "PubMed 文献", name_en: "PubMed", icon: "📚", enabled: true, timeout: 25, order: 5, estimated_duration: 25 },
  { id: "cde_reflisted", name: "CDE 参比制剂目录", name_en: "CDE Ref Listed", icon: "🇨🇳", enabled: true, timeout: 35, order: 6, estimated_duration: 35 },
  { id: "cde_trials", name: "CDE 临床试验", name_en: "CDE Trials", icon: "🔬", enabled: true, timeout: 30, order: 7, estimated_duration: 30 },
  { id: "nmpa", name: "NMPA 国家药监局", name_en: "NMPA", icon: "🏥", enabled: true, timeout: 25, order: 8, estimated_duration: 25 },
  { id: "fda_review", name: "FDA 审评报告", name_en: "FDA Review", icon: "📝", enabled: true, timeout: 50, order: 9, estimated_duration: 50 },
  { id: "cde_yzxpj", name: "CDE 一致性评价", name_en: "CDE YZXPJ", icon: "✅", enabled: true, timeout: 30, order: 10, estimated_duration: 30 },
  { id: "dailymed", name: "DailyMed 药品信息", name_en: "DailyMed", icon: "💊", enabled: true, timeout: 20, order: 11, estimated_duration: 20 },
  { id: "health_canada", name: "加拿大 DPD 产品候选", name_en: "Health Canada", icon: "🇨🇦", enabled: true, timeout: 30, order: 13, estimated_duration: 30 },
];

export async function checkSourcesHealth(): Promise<{
  checked_at: number;
  sources: SourceHealth[];
  summary: {
    total: number;
    healthy: number;
    error: number;
    not_configured: number;
  };
}> {
  const res = await fetch(`${API_BASE}/api/sources/check`);
  if (!res.ok) throw new Error(`健康检查失败: ${res.status}`);
  return res.json();
}

export async function getSystemStats(): Promise<SystemStats> {
  const res = await fetch(`${API_BASE}/api/stats`);
  if (!res.ok) throw new Error(`获取统计信息失败: ${res.status}`);
  return res.json();
}

export async function getSystemConfig(): Promise<SystemConfig> {
  const res = await fetch(`${API_BASE}/api/config`);
  if (!res.ok) throw new Error(`获取配置失败: ${res.status}`);
  return res.json();
}

export interface TaskInfo {
  task_id: string;
  drug_name: string;
  status: string;
  created_at: string | number;
  updated_at: string | number;
}

export async function fetchRecentTasks(limit: number = 20): Promise<TaskInfo[]> {
  const res = await fetch(`${API_BASE}/api/tasks/recent?limit=${limit}`);
  if (!res.ok) throw new Error(`获取任务列表失败: ${res.status}`);
  return res.json();
}

export interface GenerateReportRequest {
  drug_name: string;
  format?: "docx" | "pdf" | "markdown" | "zip";
  include_mapping_report?: boolean;
  include_llm_report?: boolean;
  evidence_bundle?: Record<string, unknown>;
  reviewed_evidence_dossier?: Record<string, unknown>;
  evidence_translation_review?: Record<string, unknown>;
  raw_data?: Record<string, unknown>;
  parsed_data?: Record<string, unknown>;
}

export interface GenerateReportResponse {
  task_id: string;
  status: string;
  created_at: string;
  estimated_time_seconds: number;
}

export interface ReportStatusResponse {
  task_id: string;
  status: "pending" | "processing" | "completed" | "failed";
  progress: number;
  message: string;
  download_url?: string;
  evidence_download_url?: string;
  report_bridge?: Record<string, unknown>;
  error?: string;
}

export async function generateReport(req: GenerateReportRequest): Promise<GenerateReportResponse> {
  return readApiJson(await fetch(`${API_BASE}/api/reports/generate`, {
    method: "POST",
    headers: await csrfHeaders(),
    body: JSON.stringify(req),
  }));
}

export async function pollReportStatus(taskId: string): Promise<ReportStatusResponse> {
  return readApiJson(await fetch(`${API_BASE}/api/reports/status/${encodeURIComponent(taskId)}`));
}
