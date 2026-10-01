import { memo } from "react";
import { type TaskStatus } from "../lib/api";
import SectionCard from "./SectionCard";
import DataRow from "./DataRow";
import LinkChip from "./LinkChip";
import ReferenceDrugTable from "./ReferenceDrugTable";
import { retrievalStatus } from "../lib/sourceProgress";

const DATASOURCE_KEY_MAP: Record<string, string> = {
  fda: "fda",
  fda_guid: "fda_guid",
  fda_review: "fda_review",
  ema: "ema",
  ich_m13a: "ich_m13a",
  pubmed: "pubmed",
  cde_reflisted: "cde_reflisted",
  cde_trials: "cde_trials",
  nmpa: "nmpa",
  cde_yzxpj: "cde_yzxpj",
  dailymed: "dailymed",
};

const ResultRenderer = memo(({ result, selectedDatasources }: { result: NonNullable<TaskStatus["result"]>; selectedDatasources?: string[] }) => {
  const d = result.data || {};
  const fda   = d.fda   as Record<string, unknown> || {};
  const fdag  = d.fda_guid as Record<string, unknown> || {};
  const ema   = d.ema   as Record<string, unknown> || {};
  const ich   = d.ich_m13a as Record<string, unknown> || {};
  const pub   = d.pubmed as Record<string, unknown> || {};
  const cdeRef    = d.cde_reflisted as Record<string, unknown> || {};
  const cdeTrials = d.cde_trials as Record<string, unknown> || {};
  const nmpa      = d.nmpa as Record<string, unknown> || {};
  const fdaReview = d.fda_review as Record<string, unknown> || {};
  const cdeYzxpj  = d.cde_yzxpj as Record<string, unknown> || {};
  const dailymed  = d.dailymed as Record<string, unknown> || {};

  const isSelected = (dsId: string) => !selectedDatasources || selectedDatasources.length === 0 || selectedDatasources.includes(dsId);

  return (
    <div className="space-y-3">
      {isSelected("fda") && (
      <SectionCard title="FDA 药品信息" icon="🇺🇸" data={fda}>
        <DataRow label="品牌名" value={String(fda.brand_name || "—")} highlight />
        <DataRow label="通用名" value={String(fda.generic_name || "—")} />
        <DataRow label="生产企业" value={String(fda.manufacturer || "—")} />
        <DataRow label="剂型" value={String(fda.dosage_form || "—")} />
        <DataRow label="PK 参数" value={String(fda.pk_parameters || "—")} />
        {fda.openfda_url && <LinkChip href={String(fda.openfda_url)}>查看 FDA Label 原文</LinkChip>}
      </SectionCard>
      )}

      {isSelected("fda_guid") && (
      <SectionCard title="FDA 生物等效性指南（PSG）" icon="📋" data={fdag}>
        <DataRow label="状态" value={String(fdag.status || "—")} />
        <DataRow label="BE 研究" value={String(fdag.be_study_type || "—")} />
        {fdag.psg_url && <LinkChip href={String(fdag.psg_url)}>查看 PSG PDF</LinkChip>}
      </SectionCard>
      )}

      {isSelected("ema") && (
      <SectionCard title="EMA 欧洲药品管理局" icon="🇪🇺" data={ema}>
        <DataRow label="状态" value={String(ema.status || "—")} />
        <DataRow label="产品" value={String(ema.products || "—")} />
      </SectionCard>
      )}

      {isSelected("ich_m13a") && (
      <SectionCard title="ICH M13A 低风险豁免" icon="🏆" data={ich}>
        <DataRow
          label="判断"
          value={ich.is_low_risk === true ? "✅ 低风险" : ich.is_low_risk === false ? "❌ 非低风险" : "⚠️ 需确认"}
          highlight={ich.is_low_risk === true}
        />
        <DataRow label="BCS 分类" value={String(ich.bcs_class || "—")} />
      </SectionCard>
      )}

      {isSelected("pubmed") && (
      <SectionCard title="PubMed 文献" icon="📚" data={pub}>
        <DataRow label="文献数" value={String(pub.count || "—")} />
        {pub.sample_titles && Array.isArray(pub.sample_titles) && (
          <ul className="mt-3 space-y-2">
            {(pub.sample_titles as string[]).slice(0, 5).map((t, i) => (
              <li key={i} className="text-sm text-muted-foreground flex gap-2 py-1.5 px-3 bg-muted/30 animate-slideUp" style={{ animationDelay: `${i * 50}ms` }}>
                <span className="text-primary mt-0.5">•</span>
                <span className="leading-snug">{t}</span>
              </li>
            ))}
          </ul>
        )}
      </SectionCard>
      )}

      {isSelected("cde_reflisted") && cdeRef && Object.keys(cdeRef).length > 0 && (
        <SectionCard title="CDE 参比制剂目录" icon="🇨🇳" data={cdeRef}>
          {Array.isArray(cdeRef.reference_drugs) && cdeRef.reference_drugs.length > 0 ? (
            <>
              <div className="flex items-center gap-3 mb-2 flex-wrap">
                <span className="text-sm text-muted-foreground">
                  共 <strong className="text-foreground">{String(cdeRef.total_count ?? cdeRef.reference_drugs.length)}</strong> 条记录
                  {cdeRef.exact_count != null && (
                    <span className="ml-1">（严格匹配 <span className="text-success font-medium">{String(cdeRef.exact_count)}</span> 条）</span>
                  )}
                </span>
                {cdeRef.source_status && (
                  <div className="flex gap-1.5 ml-auto">
                    {Object.entries(cdeRef.source_status).map(([sk, sv]: [string, any]) => (
                      <span key={sk} className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs bg-muted/50 text-muted-foreground">
                        <span className={`w-1.5 h-1.5 rounded-full ${retrievalStatus(sv) === "success" ? "bg-success" : "bg-warning"}`} />
                        {sk}: {sv.count ?? 0}
                      </span>
                    ))}
                  </div>
                )}
              </div>
              <ReferenceDrugTable drugs={cdeRef.reference_drugs as Record<string, unknown>[]} />
              {cdeRef.note && (
                <p className="mt-2 text-xs text-muted-foreground leading-relaxed">{String(cdeRef.note)}</p>
              )}
            </>
          ) : (
            <>
              <DataRow label="参比制剂名称" value={String(cdeRef.ref_drug_name || cdeRef.drug_name || "—")} highlight />
              <DataRow label="持证商" value={String(cdeRef.holder || "—")} />
              <DataRow label="规格" value={String(cdeRef.strength || cdeRef.specification || "—")} />
              <DataRow label="剂型" value={String(cdeRef.dosage_form || "—")} />
              <DataRow label="参考制剂类型" value={String(cdeRef.ref_type || cdeRef.source_type || "—")} />
            </>
          )}
        </SectionCard>
      )}

      {isSelected("cde_trials") && cdeTrials && Object.keys(cdeTrials).length > 0 && (
        <SectionCard title="CDE 临床试验" icon="🔬" data={cdeTrials}>
          <DataRow label="试验数量" value={String(cdeTrials.trial_count || "—")} highlight />
          <DataRow label="最新状态" value={String(cdeTrials.latest_status || "—")} />
          <DataRow label="申办者" value={String(cdeTrials.sponsor || "—")} />
        </SectionCard>
      )}

      {isSelected("nmpa") && nmpa && Object.keys(nmpa).length > 0 && (
        <SectionCard title="NMPA (国家药监局)" icon="🏥" data={nmpa}>
          <DataRow label="药品名称" value={String(nmpa.drug_name || "—")} highlight />
          <DataRow label="批准文号" value={String(nmpa.approval_number || "—")} />
          <DataRow label="生产企业" value={String(nmpa.manufacturer || "—")} />
          <DataRow label="规格" value={String(nmpa.specification || "—")} />
        </SectionCard>
      )}

      {isSelected("fda_review") && fdaReview && Object.keys(fdaReview).length > 0 && (
        <SectionCard title="FDA 审评报告" icon="📝" data={fdaReview}>
          <DataRow label="申请号" value={String(fdaReview.application_number || "—")} highlight />
          <DataRow label="审评类型" value={String(fdaReview.review_type || "—")} />
          <DataRow label="提交日期" value={String(fdaReview.submission_date || "—")} />
          <DataRow label="审批日期" value={String(fdaReview.approval_date || "—")} />
          {fdaReview.doc_url && <LinkChip href={String(fdaReview.doc_url)}>查看 FDA Review 原文</LinkChip>}
        </SectionCard>
      )}

      {isSelected("cde_yzxpj") && cdeYzxpj && Object.keys(cdeYzxpj).length > 0 && (
        <SectionCard title="CDE 一致性评价" icon="✅" data={cdeYzxpj}>
          <DataRow label="评价状态" value={String(cdeYzxpj.status || "—")} highlight />
          <DataRow label="受理号" value={String(cdeYzxpj.acceptance_no || "—")} />
          <DataRow label="申请人" value={String(cdeYzxpj.applicant || "—")} />
          <DataRow label="结论" value={String(cdeYzxpj.conclusion || "—")} />
        </SectionCard>
      )}

      {isSelected("dailymed") && dailymed && Object.keys(dailymed).length > 0 && (
        <SectionCard title="DailyMed 药品信息" icon="💊" data={dailymed}>
          <DataRow label="药品名称" value={String(dailymed.drug_name || "—")} highlight />
          <DataRow label="活性成分" value={String(dailymed.active_ingredient || "—")} />
          <DataRow label="剂型" value={String(dailymed.dosage_form || "—")} />
          <DataRow label="给药途径" value={String(dailymed.route || "—")} />
          {dailymed.label_url && <LinkChip href={String(dailymed.label_url)}>查看 DailyMed Label</LinkChip>}
        </SectionCard>
      )}
    </div>
  );
});

export default ResultRenderer;
export { DATASOURCE_KEY_MAP };
