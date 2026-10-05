import { useEffect, useRef, useState } from 'react'
import { downloadControlledReport, pollControlledReport, readEvidenceFile, submitControlledReport,
  type ControlledReportStatus, type SelectedEvidenceFile } from '../lib/controlledReports'

export default function ReviewedEvidenceUpload() {
  const [selected, setSelected] = useState<SelectedEvidenceFile | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [status, setStatus] = useState<ControlledReportStatus | null>(null)
  const [downloaded, setDownloaded] = useState(false)
  const active = useRef(true)
  const actionLock = useRef(false)
  const selectionSequence = useRef(0)
  useEffect(() => { active.current = true; return () => { active.current = false } }, [])

  async function selectFile(file?: File) {
    const sequence = ++selectionSequence.current
    setSelected(null); setError(''); setStatus(null); setDownloaded(false)
    if (!file) return
    try {
      const result = await readEvidenceFile(file)
      if (active.current && sequence === selectionSequence.current) setSelected(result)
    } catch (err) {
      if (active.current && sequence === selectionSequence.current) setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function submit() {
    if (!selected || actionLock.current) return
    actionLock.current = true; setBusy(true); setError(''); setStatus(null); setDownloaded(false)
    try {
      const common = { drug_name: selected.drug, format: 'zip' as const }
      const request = selected.kind === 'reviewed_evidence_dossier'
        ? { ...common, reviewed_evidence_dossier: selected.payload }
        : { ...common, evidence_bundle: selected.payload }
      const submission = await submitControlledReport(request)
      const deadline = Date.now() + 120000
      while (active.current) {
        const current = await pollControlledReport(submission.task_id)
        if (!active.current) return
        setStatus(current)
        if (current.status === 'failed') throw new Error(current.error || current.message || '报告生成失败')
        if (current.status === 'completed') {
          if (!current.evidence_download_url) throw new Error('完整报告附件下载链接缺失')
          return
        }
        if (Date.now() >= deadline) throw new Error('报告仍未完成，请稍后重新提交或查询任务状态')
        await new Promise(resolve => setTimeout(resolve, 1500))
      }
    } catch (err) {
      if (active.current) setError(err instanceof Error ? err.message : String(err))
    } finally {
      actionLock.current = false
      if (active.current) setBusy(false)
    }
  }

  async function download() {
    if (!status?.evidence_download_url || actionLock.current || downloaded) return
    actionLock.current = true; setBusy(true); setError('')
    try {
      const blob = await downloadControlledReport(status.evidence_download_url)
      const url = URL.createObjectURL(blob)
      try {
        const anchor = document.createElement('a')
        anchor.href = url; anchor.download = `${selected?.drug || 'Matrix'}_证据报告草稿.zip`
        document.body.appendChild(anchor); anchor.click(); anchor.remove()
      } finally { URL.revokeObjectURL(url) }
      if (active.current) setDownloaded(true)
    } catch (err) {
      if (active.current) setError(err instanceof Error ? err.message : String(err))
    } finally {
      actionLock.current = false
      if (active.current) setBusy(false)
    }
  }

  return (
    <section aria-label="从整理证据生成报告" className="card p-6 space-y-3">
      <h3 className="text-lg font-semibold">从已整理证据生成中文报告</h3>
      <p className="text-sm text-muted-foreground">
        选择本机证据 JSON，确认后将所选内容提交到当前报告服务。完整所选原文与译文随报告保留；待审材料继续列为缺口。此入口不调用模型。
      </p>
      <label className="block text-sm" htmlFor="reviewed-evidence-file">选择本机证据 JSON</label>
      <input id="reviewed-evidence-file" type="file" accept=".json,application/json" disabled={busy}
        onChange={event => { void selectFile(event.target.files?.[0]) }} className="block w-full text-sm" />
      {selected && <div className="text-sm space-y-1">
        <p>{selected.fileName} · {selected.drug}</p>
        <p>{selected.title}</p>
        <p>{selected.sourceCount} 个来源，{selected.statementCount} 条陈述；记录与语义仍须独立复核。</p>
      </div>}
      <button type="button" className="btn btn-primary text-sm" disabled={!selected || busy} onClick={() => { void submit() }}>
        {busy && !status?.evidence_download_url ? '正在生成草稿…' : '提交所选证据并生成草稿'}
      </button>
      {status && <p role="status" className="text-sm">
        {status.status === 'completed' ? '十四章草稿及完整证据附件已生成，待独立复核。' : `${status.message} (${status.progress}%)`}
      </p>}
      {status?.status === 'completed' && <button type="button" className="btn text-sm" disabled={busy || downloaded} onClick={() => { void download() }}>
        {downloaded ? '完整证据包已下载' : '下载 Word、原文中译与完整证据包'}
      </button>}
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    </section>
  )
}
