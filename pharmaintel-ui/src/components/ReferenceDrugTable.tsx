export default function ReferenceDrugTable({ drugs }: { drugs: Record<string, unknown>[] }) {
  if (!drugs || drugs.length === 0) return null;
  const sourceColorMap: Record<string, string> = {
    drugfuture: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300",
    yaozh: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-300",
    builtin: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300",
    builtin_file: "bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300",
  };
  const sourceLabelMap: Record<string, string> = {
    drugfuture: "drugfuture",
    yaozh: "药智网",
    builtin: "内置缓存",
    builtin_file: "文件缓存",
  };
  return (
    <div className="mt-3 overflow-x-auto rounded-lg border border-border">
      <table className="min-w-full text-xs sm:text-sm">
        <thead>
          <tr className="bg-muted/50 sticky top-0">
            <th className="px-2 py-2.5 text-left font-medium text-muted-foreground whitespace-nowrap">#</th>
            <th className="px-2 py-2.5 text-left font-medium text-foreground whitespace-nowrap">药品名称</th>
            <th className="px-2 py-2.5 text-left font-medium text-foreground whitespace-nowrap hidden md:table-cell">英文名称</th>
            <th className="px-2 py-2.5 text-center font-medium text-foreground whitespace-nowrap">剂型</th>
            <th className="px-2 py-2.5 text-left font-medium text-foreground whitespace-nowrap">规格</th>
            <th className="px-2 py-2.5 text-left font-medium text-foreground whitespace-nowrap hidden lg:table-cell">持证商</th>
            <th className="px-2 py-2.5 text-left font-medium text-foreground whitespace-nowrap hidden xl:table-cell">备注</th>
            <th className="px-2 py-2.5 text-center font-medium text-foreground whitespace-nowrap">状态</th>
            <th className="px-2 py-2.5 text-center font-medium text-foreground whitespace-nowrap">来源</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {drugs.map((drug, idx) => {
            const src = String(drug.source || drug.source_name || "—");
            const matchType = String(drug.match_type || "exact");
            const status = String(drug.approval_status || "—");
            const isRef = status === "正式通稿";
            return (
              <tr key={idx} className={`hover:bg-muted/30 transition-colors ${matchType === "reference" ? "opacity-70" : ""}`}>
                <td className="px-2 py-2 text-muted-foreground">{idx + 1}</td>
                <td className="px-2 py-2 font-medium text-foreground max-w-[160px] truncate" title={String(drug.drug_name || "")}>
                  {String(drug.drug_name || "—")}
                </td>
                <td className="px-2 py-2 text-muted-foreground max-w-[180px] truncate hidden md:table-cell" title={String(drug.english_name || "")}>
                  {String(drug.english_name || "—")}
                </td>
                <td className="px-2 py-2 text-center">
                  <span className="inline-block px-1.5 py-0.5 rounded bg-secondary text-secondary-foreground text-xs">
                    {String(drug.dosage_form || "—")}
                  </span>
                </td>
                <td className="px-2 py-2 text-foreground font-mono text-xs">{String(drug.specification || "—")}</td>
                <td className="px-2 py-2 text-muted-foreground max-w-[180px] truncate hidden lg:table-cell" title={String(drug.holder || "")}>
                  {String(drug.holder || "—")}
                </td>
                <td className="px-2 py-2 text-muted-foreground max-w-[150px] truncate hidden xl:table-cell" title={String(drug.source_type || "")}>
                  {String(drug.source_type || "—").slice(0, 20)}
                </td>
                <td className="px-2 py-2 text-center">
                  {isRef ? (
                    <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full bg-success/10 text-success text-xs font-medium">
                      ✓ 正式
                    </span>
                  ) : status !== "—" && status !== "" ? (
                    <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full bg-warning/10 text-warning text-xs">
                      {status.slice(0, 4)}
                    </span>
                  ) : (
                    <span className="text-muted-foreground">—</span>
                  )}
                </td>
                <td className="px-2 py-2 text-center">
                  <span className={`inline-flex items-center px-1.5 py-0.5 rounded-full text-xs font-medium ${sourceColorMap[src] || "bg-gray-100 text-gray-600"}`}>
                    {sourceLabelMap[src] || src}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
