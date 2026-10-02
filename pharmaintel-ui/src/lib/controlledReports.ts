import { API_BASE } from './api'

/** Consumes an existing evidence bundle; this helper does not approve evidence. */
interface ControlledReportCommon {
  drug_name: string
  format: 'docx' | 'markdown' | 'zip'
  include_mapping_report?: boolean
  raw_data?: Record<string, unknown>
  parsed_data?: Record<string, unknown>
  evidence_translation_review?: Record<string, unknown>
}

export type ControlledReportRequest = ControlledReportCommon & (
  { evidence_bundle: Record<string, unknown>; reviewed_evidence_dossier?: never } |
  { reviewed_evidence_dossier: Record<string, unknown>; evidence_bundle?: never; evidence_translation_review?: never }
)

export interface SelectedEvidenceFile {
  fileName: string
  title: string
  drug: string
  kind: 'reviewed_evidence_dossier' | 'evidence_bundle'
  sourceCount: number
  statementCount: number
  payload: Record<string, unknown>
}

/** Reads only the file explicitly selected by the user; performs no upload. */
export async function readEvidenceFile(file: File): Promise<SelectedEvidenceFile> {
  if (file.size > 20 * 1024 * 1024) throw new Error('证据 JSON 超过 20 MB，请按本次报告范围整理')
  let value: unknown
  try { value = JSON.parse(await file.text()) } catch { throw new Error('文件不是有效的 JSON') }
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('证据文件必须为 JSON 对象')
  const payload = value as Record<string, unknown>
  const kind = payload.kind === 'reviewed_evidence_dossier' ? 'reviewed_evidence_dossier' : 'evidence_bundle'
  if (payload.schema_version !== 1 || (payload.kind !== undefined && payload.kind !== 'reviewed_evidence_dossier')) {
    throw new Error('请选择受支持的整理证据台账或已有证据包')
  }
  if (typeof payload.drug !== 'string' || !payload.drug.trim() || typeof payload.title !== 'string' || !payload.title.trim()) {
    throw new Error('证据文件缺少药名或报告题名')
  }
  const statements = kind === 'reviewed_evidence_dossier' ? payload.claims : payload.evidence
  if (!Array.isArray(payload.sources) || !Array.isArray(statements) ||
      (kind === 'reviewed_evidence_dossier' && !Array.isArray(payload.segments))) {
    throw new Error('请选择已按来源、选段和陈述整理的证据文件；原始查询数据不能直接作为正文')
  }
  return { fileName: file.name, title: payload.title, drug: payload.drug, kind,
    sourceCount: payload.sources.length, statementCount: statements.length, payload }
}

export interface ControlledReportSubmission {
  task_id: string
  status: string
  created_at: string
  estimated_time_seconds: number
}

export interface ControlledReportStatus {
  task_id: string
  status: 'pending' | 'processing' | 'completed' | 'failed'
  progress: number
  phase: string
  message: string
  error?: string | null
  download_url?: string | null
  evidence_download_url?: string | null
  report_bridge?: Record<string, unknown> | null
}

export async function submitControlledReport(request: ControlledReportRequest): Promise<ControlledReportSubmission> {
  // The server consumes a CSRF token after a mutation. Obtain a fresh token
  // for each submission; failure must stop before sending report evidence.
  const tokenResponse = await fetch(`${API_BASE}/api/csrf-token`)
  if (!tokenResponse.ok) throw new Error(`受控报告安全令牌获取失败: ${tokenResponse.status}`)
  const tokenPayload = await tokenResponse.json()
  const token = tokenPayload?.csrf_token
  if (typeof token !== 'string' || !token.trim()) {
    throw new Error('受控报告安全令牌缺失或无效')
  }

  const response = await fetch(`${API_BASE}/api/reports/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': token },
    body: JSON.stringify({ ...request, include_llm_report: false }),
  })
  if (!response.ok) throw new Error(`受控报告提交失败: ${response.status}`)
  return response.json()
}

export async function pollControlledReport(taskId: string): Promise<ControlledReportStatus> {
  const response = await fetch(`${API_BASE}/api/reports/status/${encodeURIComponent(taskId)}`)
  if (!response.ok) throw new Error(`受控报告状态查询失败: ${response.status}`)
  return response.json()
}

/** Use the exact server-returned link once, including its signature and expiry. */
export async function downloadControlledReport(signedPath: string): Promise<Blob> {
  if (!/^\/api\/reports\/download\/[^/?#]+\?/.test(signedPath)) {
    throw new Error('受控报告下载路径无效')
  }
  const response = await fetch(`${API_BASE}${signedPath}`)
  if (!response.ok) throw new Error(`受控报告下载失败: ${response.status}`)
  return response.blob()
}
