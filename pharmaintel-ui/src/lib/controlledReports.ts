import { API_BASE } from './api'

/** Consumes an existing evidence bundle; this helper does not approve evidence. */
export interface ControlledReportRequest {
  drug_name: string
  format: 'docx' | 'markdown' | 'zip'
  evidence_bundle: Record<string, unknown>
  include_mapping_report?: boolean
  raw_data?: Record<string, unknown>
  parsed_data?: Record<string, unknown>
  evidence_translation_review?: Record<string, unknown>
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
