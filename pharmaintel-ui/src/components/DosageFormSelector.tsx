import { useState, useMemo } from "react";

export interface DosageForm {
  code: string;
  name: string;
  category: string;
  aliases: string[];
  common_units: string[];
  description: string;
}

export const DOSAGE_FORM_CATEGORIES: Record<string, { name: string; icon: string }> = {
  ORAL_SOLID: { name: "口服固体制剂", icon: "💊" },
  ORAL_LIQUID: { name: "口服液体制剂", icon: "🧪" },
  INJECTION: { name: "注射剂", icon: "💉" },
  TOPICAL: { name: "外用制剂", icon: "🧴" },
  INHALATION: { name: "吸入制剂", icon: "🌬️" },
  OTHER: { name: "其他", icon: "📋" },
};

export const DOSAGE_FORMS: DosageForm[] = [
  { code: "tablet", name: "片剂", category: "ORAL_SOLID", aliases: ["片", "素片"], common_units: ["mg", "g"], description: "普通口服片剂" },
  { code: "coated_tablet", name: "薄膜衣片", category: "ORAL_SOLID", aliases: ["包衣片"], common_units: ["mg", "g"], description: "表面包有薄膜衣层的片剂" },
  { code: "sustained_release_tablet", name: "缓释片", category: "ORAL_SOLID", aliases: ["SR片"], common_units: ["mg", "g"], description: "缓慢释放药物的片剂" },
  { code: "controlled_release_tablet", name: "控释片", category: "ORAL_SOLID", aliases: ["CR片"], common_units: ["mg", "g"], description: "恒速释放药物的片剂" },
  { code: "enteric_coated_tablet", name: "肠溶片", category: "ORAL_SOLID", aliases: ["EC片"], common_units: ["mg", "g"], description: "在肠道溶解的片剂" },
  { code: "dispersible_tablet", name: "分散片", category: "ORAL_SOLID", aliases: ["水分散片"], common_units: ["mg", "g"], description: "在水中迅速崩解的片剂" },
  { code: "orally_disintegrating_tablet", name: "口崩片", category: "ORAL_SOLID", aliases: ["ODT"], common_units: ["mg", "g"], description: "在口腔内迅速崩解的片剂" },
  { code: "capsule", name: "胶囊剂", category: "ORAL_SOLID", aliases: ["胶囊"], common_units: ["mg", "g"], description: "药物装于胶囊壳中" },
  { code: "sustained_release_capsule", name: "缓释胶囊", category: "ORAL_SOLID", aliases: ["SR胶囊"], common_units: ["mg", "g"], description: "缓慢释放药物的胶囊" },
  { code: "granule", name: "颗粒剂", category: "ORAL_SOLID", aliases: ["颗粒"], common_units: ["mg", "g"], description: "颗粒状口服制剂" },
  { code: "powder", name: "散剂", category: "ORAL_SOLID", aliases: ["粉剂"], common_units: ["mg", "g"], description: "粉末状口服制剂" },
  { code: "syrup", name: "糖浆剂", category: "ORAL_LIQUID", aliases: ["糖浆"], common_units: ["mg/ml", "ml"], description: "含糖的口服液体制剂" },
  { code: "oral_solution", name: "口服溶液", category: "ORAL_LIQUID", aliases: ["口服液"], common_units: ["mg/ml", "ml"], description: "口服液体制剂" },
  { code: "suspension", name: "混悬剂", category: "ORAL_LIQUID", aliases: ["混悬液"], common_units: ["mg/ml", "ml"], description: "药物微粒分散在液体中" },
  { code: "emulsion", name: "乳剂", category: "ORAL_LIQUID", aliases: ["乳液"], common_units: ["mg/ml", "ml"], description: "乳状液体制剂" },
  { code: "injection", name: "注射剂", category: "INJECTION", aliases: ["针剂", "注射液"], common_units: ["mg/ml", "ml"], description: "供注射用的制剂" },
  { code: "lyophilized_powder", name: "冻干粉针", category: "INJECTION", aliases: ["冻干粉"], common_units: ["mg", "g"], description: "冷冻干燥的注射用粉末" },
  { code: "infusion", name: "大输液", category: "INJECTION", aliases: ["输液"], common_units: ["mg/ml", "ml"], description: "静脉滴注用大容量注射液" },
  { code: "ointment", name: "软膏剂", category: "TOPICAL", aliases: ["软膏"], common_units: ["%", "g"], description: "半固体外用制剂" },
  { code: "cream", name: "乳膏剂", category: "TOPICAL", aliases: ["乳膏", "霜剂"], common_units: ["%", "g"], description: "乳状半固体制剂" },
  { code: "gel", name: "凝胶剂", category: "TOPICAL", aliases: ["凝胶"], common_units: ["%", "g"], description: "凝胶状外用制剂" },
  { code: "patch", name: "贴剂", category: "TOPICAL", aliases: ["贴片", "透皮贴"], common_units: ["mg", "mg/h"], description: "贴于皮肤的制剂" },
  { code: "eye_drops", name: "滴眼剂", category: "TOPICAL", aliases: ["眼药水"], common_units: ["mg/ml", "ml"], description: "眼部用药" },
  { code: "ear_drops", name: "滴耳剂", category: "TOPICAL", aliases: ["耳药水"], common_units: ["mg/ml", "ml"], description: "耳部用药" },
  { code: "nasal_spray", name: "鼻喷剂", category: "INHALATION", aliases: ["喷雾剂"], common_units: ["mg", "mg/喷"], description: "鼻腔喷雾制剂" },
  { code: "inhaler", name: "吸入剂", category: "INHALATION", aliases: ["气雾剂"], common_units: ["mg", "μg"], description: "吸入给药制剂" },
  { code: "nebulizer", name: "雾化剂", category: "INHALATION", aliases: ["雾化液"], common_units: ["mg/ml", "ml"], description: "雾化吸入制剂" },
  { code: "suppository", name: "栓剂", category: "OTHER", aliases: ["栓"], common_units: ["mg", "g"], description: "直肠或阴道用固体制剂" },
];

interface DosageFormSelectorProps {
  value: DosageForm | null;
  onChange: (form: DosageForm) => void;
  onCustomInput?: (name: string) => void;
}

export default function DosageFormSelector({ value, onChange, onCustomInput }: DosageFormSelectorProps) {
  const [search, setSearch] = useState("");
  const [showCustom, setShowCustom] = useState(false);
  const [customName, setCustomName] = useState("");
  const [expandedCategory, setExpandedCategory] = useState<string | null>("ORAL_SOLID");

  const filteredForms = useMemo(() => {
    if (!search.trim()) return DOSAGE_FORMS;
    const q = search.toLowerCase();
    return DOSAGE_FORMS.filter(
      f => f.name.includes(search) || f.code.includes(q) || f.aliases.some(a => a.toLowerCase().includes(q))
    );
  }, [search]);

  const groupedForms = useMemo(() => {
    const groups: Record<string, DosageForm[]> = {};
    for (const form of filteredForms) {
      if (!groups[form.category]) groups[form.category] = [];
      groups[form.category].push(form);
    }
    return groups;
  }, [filteredForms]);

  const handleCustomSubmit = () => {
    if (customName.trim() && onCustomInput) {
      onCustomInput(customName.trim());
      setShowCustom(false);
      setCustomName("");
    }
  };

  return (
    <div className="bg-white rounded-2xl shadow-lg border border-gray-200 p-6 animate-fadeIn">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold text-slate-800 flex items-center gap-2">
          <span>💊</span> 选择剂型
          <span className="text-xs text-red-500 font-normal">（必选）</span>
        </h3>
        <button
          onClick={() => setShowCustom(!showCustom)}
          className="text-xs text-blue-600 hover:text-blue-800 underline underline-offset-2"
        >
          {showCustom ? "选择预设" : "自定义剂型"}
        </button>
      </div>

      {showCustom ? (
        <div className="space-y-3">
          <input
            type="text"
            value={customName}
            onChange={e => setCustomName(e.target.value)}
            onKeyDown={e => e.key === "Enter" && handleCustomSubmit()}
            placeholder="输入自定义剂型名称"
            className="w-full px-4 py-3 border border-gray-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          <button
            onClick={handleCustomSubmit}
            disabled={!customName.trim()}
            className="w-full py-2 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-300 text-white rounded-xl text-sm font-medium transition-colors"
          >
            确认自定义剂型
          </button>
        </div>
      ) : (
        <>
          <div className="mb-4">
            <input
              type="text"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="搜索剂型..."
              className="w-full px-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-gray-50"
            />
          </div>

          <div className="max-h-80 overflow-y-auto space-y-3">
            {Object.entries(groupedForms).map(([category, forms]) => (
              <div key={category} className="border border-gray-100 rounded-xl overflow-hidden">
                <button
                  onClick={() => setExpandedCategory(expandedCategory === category ? null : category)}
                  className="w-full px-4 py-2.5 bg-gradient-to-r from-slate-50 to-white flex items-center justify-between hover:from-slate-100 hover:to-slate-50 transition-colors"
                >
                  <span className="flex items-center gap-2 text-sm font-medium text-slate-700">
                    <span>{DOSAGE_FORM_CATEGORIES[category]?.icon || "📋"}</span>
                    <span>{DOSAGE_FORM_CATEGORIES[category]?.name || category}</span>
                    <span className="text-xs text-gray-400">({forms.length})</span>
                  </span>
                  <svg
                    className={`w-4 h-4 text-gray-400 transition-transform ${expandedCategory === category ? "rotate-180" : ""}`}
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                  >
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                  </svg>
                </button>
                {expandedCategory === category && (
                  <div className="p-2 grid grid-cols-2 sm:grid-cols-3 gap-2">
                    {forms.map(form => (
                      <button
                        key={form.code}
                        onClick={() => onChange(form)}
                        className={`px-3 py-2 rounded-lg text-sm text-left transition-all ${
                          value?.code === form.code
                            ? "bg-blue-600 text-white shadow-md"
                            : "bg-gray-50 hover:bg-blue-50 hover:text-blue-700 text-gray-700"
                        }`}
                      >
                        <div className="font-medium">{form.name}</div>
                        {form.aliases.length > 0 && (
                          <div className={`text-xs mt-0.5 ${value?.code === form.code ? "text-blue-100" : "text-gray-400"}`}>
                            {form.aliases.slice(0, 2).join(" / ")}
                          </div>
                        )}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </>
      )}

      {value && (
        <div className="mt-4 p-3 bg-blue-50 rounded-xl border border-blue-100">
          <div className="flex items-center gap-2">
            <span className="text-blue-600">✓</span>
            <span className="text-sm font-medium text-blue-800">已选择：{value.name}</span>
            {value.description && (
              <span className="text-xs text-blue-600">({value.description})</span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
