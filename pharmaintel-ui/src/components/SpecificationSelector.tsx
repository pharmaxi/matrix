import { useState, useMemo } from "react";
import type { DosageForm } from "./DosageFormSelector";

export interface Specification {
  value: string;
  unit: string;
  display_name: string;
}

export const COMMON_SPECIFICATIONS: Record<string, Specification[]> = {
  tablet: [
    { value: "5", unit: "mg", display_name: "5mg" },
    { value: "10", unit: "mg", display_name: "10mg" },
    { value: "20", unit: "mg", display_name: "20mg" },
    { value: "25", unit: "mg", display_name: "25mg" },
    { value: "50", unit: "mg", display_name: "50mg" },
    { value: "100", unit: "mg", display_name: "100mg" },
    { value: "200", unit: "mg", display_name: "200mg" },
    { value: "500", unit: "mg", display_name: "500mg" },
  ],
  capsule: [
    { value: "25", unit: "mg", display_name: "25mg" },
    { value: "50", unit: "mg", display_name: "50mg" },
    { value: "100", unit: "mg", display_name: "100mg" },
    { value: "150", unit: "mg", display_name: "150mg" },
    { value: "200", unit: "mg", display_name: "200mg" },
  ],
  injection: [
    { value: "1", unit: "mg/ml", display_name: "1mg/ml" },
    { value: "5", unit: "mg/ml", display_name: "5mg/ml" },
    { value: "10", unit: "mg/ml", display_name: "10mg/ml" },
    { value: "2ml", unit: "", display_name: "2ml" },
    { value: "5ml", unit: "", display_name: "5ml" },
    { value: "10ml", unit: "", display_name: "10ml" },
  ],
  syrup: [
    { value: "5", unit: "mg/5ml", display_name: "5mg/5ml" },
    { value: "10", unit: "mg/5ml", display_name: "10mg/5ml" },
    { value: "100", unit: "ml", display_name: "100ml" },
    { value: "150", unit: "ml", display_name: "150ml" },
  ],
  oral_solution: [
    { value: "1", unit: "mg/ml", display_name: "1mg/ml" },
    { value: "5", unit: "mg/ml", display_name: "5mg/ml" },
    { value: "10", unit: "mg/ml", display_name: "10mg/ml" },
  ],
  ointment: [
    { value: "0.1", unit: "%", display_name: "0.1%" },
    { value: "0.5", unit: "%", display_name: "0.5%" },
    { value: "1", unit: "%", display_name: "1%" },
    { value: "2", unit: "%", display_name: "2%" },
    { value: "10", unit: "g", display_name: "10g" },
    { value: "20", unit: "g", display_name: "20g" },
  ],
  cream: [
    { value: "0.1", unit: "%", display_name: "0.1%" },
    { value: "0.5", unit: "%", display_name: "0.5%" },
    { value: "1", unit: "%", display_name: "1%" },
    { value: "10", unit: "g", display_name: "10g" },
    { value: "20", unit: "g", display_name: "20g" },
  ],
  patch: [
    { value: "2.5", unit: "mg", display_name: "2.5mg" },
    { value: "5", unit: "mg", display_name: "5mg" },
    { value: "10", unit: "mg", display_name: "10mg" },
  ],
  inhaler: [
    { value: "50", unit: "μg", display_name: "50μg" },
    { value: "100", unit: "μg", display_name: "100μg" },
    { value: "200", unit: "μg", display_name: "200μg" },
    { value: "250", unit: "μg", display_name: "250μg" },
    { value: "500", unit: "μg", display_name: "500μg" },
  ],
  eye_drops: [
    { value: "0.1", unit: "%", display_name: "0.1%" },
    { value: "0.3", unit: "%", display_name: "0.3%" },
    { value: "0.5", unit: "%", display_name: "0.5%" },
    { value: "5", unit: "ml", display_name: "5ml" },
  ],
};

const SPEC_PATTERN = /^(\d+(?:\.\d+)?)\s*(mg|g|ml|μg|mcg|%|mg\/ml|mg\/5ml|mg\/h|μg\/喷)?$/i;

interface SpecificationSelectorProps {
  dosageForm: DosageForm | null;
  value: Specification | null;
  onChange: (spec: Specification | null) => void;
  onSkip: () => void;
}

export default function SpecificationSelector({ dosageForm, value, onChange, onSkip }: SpecificationSelectorProps) {
  const [customInput, setCustomInput] = useState("");
  const [error, setError] = useState<string | null>(null);

  const commonSpecs = useMemo(() => {
    if (!dosageForm) return [];
    return COMMON_SPECIFICATIONS[dosageForm.code] || [];
  }, [dosageForm]);

  const validateSpec = (input: string): { valid: boolean; spec?: Specification; error?: string } => {
    const trimmed = input.trim();
    if (!trimmed) {
      return { valid: true, spec: undefined };
    }

    const match = trimmed.match(SPEC_PATTERN);
    if (!match) {
      return { valid: false, error: "格式无效，请使用如 30mg、10ml、0.5% 等格式" };
    }

    const [, val, unit = "mg"] = match;
    return {
      valid: true,
      spec: {
        value: val,
        unit: unit.toLowerCase(),
        display_name: `${val}${unit}`,
      },
    };
  };

  const handleCustomSubmit = () => {
    const result = validateSpec(customInput);
    if (result.valid) {
      setError(null);
      onChange(result.spec || null);
    } else {
      setError(result.error || "无效格式");
    }
  };

  const handleSelectCommon = (spec: Specification) => {
    setError(null);
    onChange(spec);
  };

  return (
    <div className="bg-white rounded-2xl shadow-lg border border-gray-200 p-6 animate-fadeIn">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold text-slate-800 flex items-center gap-2">
          <span>📏</span> 选择规格
          <span className="text-xs text-gray-400 font-normal">（可选）</span>
        </h3>
        <button
          onClick={onSkip}
          className="text-xs text-gray-500 hover:text-gray-700 underline underline-offset-2"
        >
          跳过此步骤
        </button>
      </div>

      {dosageForm && (
        <div className="mb-4 p-2 bg-gray-50 rounded-lg text-sm text-gray-600">
          当前剂型：<span className="font-medium text-slate-700">{dosageForm.name}</span>
        </div>
      )}

      {commonSpecs.length > 0 && (
        <div className="mb-4">
          <p className="text-xs text-gray-500 mb-2">常用规格：</p>
          <div className="flex flex-wrap gap-2">
            {commonSpecs.map((spec, i) => (
              <button
                key={i}
                onClick={() => handleSelectCommon(spec)}
                className={`px-3 py-1.5 rounded-lg text-sm transition-all ${
                  value?.display_name === spec.display_name
                    ? "bg-blue-600 text-white shadow-md"
                    : "bg-gray-100 hover:bg-blue-50 hover:text-blue-700 text-gray-700"
                }`}
              >
                {spec.display_name}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="space-y-3">
        <p className="text-xs text-gray-500">自定义规格：</p>
        <div className="flex gap-2">
          <input
            type="text"
            value={customInput}
            onChange={e => {
              setCustomInput(e.target.value);
              setError(null);
            }}
            onKeyDown={e => e.key === "Enter" && handleCustomSubmit()}
            placeholder="如：30mg、10ml、0.5%"
            className="flex-1 px-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-gray-50"
          />
          <button
            onClick={handleCustomSubmit}
            disabled={!customInput.trim()}
            className="px-4 py-2.5 bg-slate-800 hover:bg-slate-700 disabled:bg-gray-300 text-white rounded-xl text-sm font-medium transition-colors"
          >
            确认
          </button>
        </div>
        {error && (
          <p className="text-xs text-red-500 flex items-center gap-1">
            <span>⚠️</span> {error}
          </p>
        )}
      </div>

      {value && (
        <div className="mt-4 p-3 bg-green-50 rounded-xl border border-green-100">
          <div className="flex items-center gap-2">
            <span className="text-green-600">✓</span>
            <span className="text-sm font-medium text-green-800">已选择规格：{value.display_name}</span>
          </div>
        </div>
      )}

      {!value && (
        <div className="mt-4 p-3 bg-gray-50 rounded-xl border border-gray-100">
          <div className="flex items-center gap-2">
            <span className="text-gray-400">○</span>
            <span className="text-sm text-gray-500">未指定规格（将查询所有规格）</span>
          </div>
        </div>
      )}
    </div>
  );
}
