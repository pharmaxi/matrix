import { useState, useMemo, useRef, useEffect, useCallback } from "react";
import { createPortal } from "react-dom";
import type { DosageForm } from "./DosageFormDropdown";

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

interface SpecificationDropdownProps {
  dosageForm: DosageForm | null;
  value: Specification | null;
  onChange: (spec: Specification | null) => void;
}

export default function SpecificationDropdown({ dosageForm, value, onChange }: SpecificationDropdownProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [customInput, setCustomInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [dropdownPosition, setDropdownPosition] = useState({ top: 0, left: 0, width: 0 });
  const buttonRef = useRef<HTMLButtonElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);

  const updatePosition = useCallback(() => {
    if (buttonRef.current) {
      const rect = buttonRef.current.getBoundingClientRect();
      setDropdownPosition({
        top: rect.bottom + window.scrollY + 8,
        left: rect.left + window.scrollX,
        width: Math.max(rect.width, 280)
      });
    }
  }, []);

  useEffect(() => {
    if (isOpen) {
      updatePosition();
      const handleScroll = () => updatePosition();
      const handleResize = () => updatePosition();
      window.addEventListener('scroll', handleScroll, true);
      window.addEventListener('resize', handleResize);
      return () => {
        window.removeEventListener('scroll', handleScroll, true);
        window.removeEventListener('resize', handleResize);
      };
    }
  }, [isOpen, updatePosition]);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        dropdownRef.current && !dropdownRef.current.contains(event.target as Node) &&
        buttonRef.current && !buttonRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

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
      return { valid: false, error: "格式无效，如 30mg、10ml" };
    }
    const [, val, unit = "mg"] = match;
    return {
      valid: true,
      spec: { value: val, unit: unit.toLowerCase(), display_name: `${val}${unit}` },
    };
  };

  const handleSelect = (spec: Specification) => {
    onChange(spec);
    setIsOpen(false);
    setError(null);
  };

  const handleSkip = () => {
    onChange(null);
    setIsOpen(false);
    setError(null);
  };

  const handleCustomSubmit = () => {
    const result = validateSpec(customInput);
    if (result.valid && result.spec) {
      onChange(result.spec);
      setIsOpen(false);
      setCustomInput("");
      setError(null);
    } else if (result.valid) {
      handleSkip();
    } else {
      setError(result.error || "无效格式");
    }
  };

  const dropdownContent = isOpen && dosageForm && (
    <div 
      ref={dropdownRef}
      className="fixed z-[9999] bg-white dark:bg-slate-800 rounded-xl shadow-2xl border border-gray-200 dark:border-slate-700 overflow-hidden animate-slideDown"
      style={{
        top: dropdownPosition.top,
        left: dropdownPosition.left,
        width: dropdownPosition.width
      }}
    >
      {commonSpecs.length > 0 && (
        <div className="p-3 border-b border-gray-100 dark:border-slate-700">
          <p className="text-xs text-gray-500 dark:text-slate-400 mb-2">常用规格：</p>
          <div className="flex flex-wrap gap-2">
            {commonSpecs.map((spec, i) => (
              <button
                key={i}
                onClick={() => handleSelect(spec)}
                className={`px-3 py-1.5 rounded-lg text-sm transition-all ${
                  value?.display_name === spec.display_name
                    ? "bg-blue-600 text-white"
                    : "bg-gray-100 dark:bg-slate-700 hover:bg-blue-50 dark:hover:bg-slate-600 text-gray-700 dark:text-slate-200"
                }`}
              >
                {spec.display_name}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="p-3 border-b border-gray-100 dark:border-slate-700">
        <p className="text-xs text-gray-500 dark:text-slate-400 mb-2">自定义规格：</p>
        <div className="flex gap-2">
          <input
            type="text"
            value={customInput}
            onChange={e => { setCustomInput(e.target.value); setError(null); }}
            onKeyDown={e => e.key === "Enter" && handleCustomSubmit()}
            placeholder="如 30mg、10ml"
            className="flex-1 px-3 py-2 border border-gray-200 dark:border-slate-600 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-gray-50 dark:bg-slate-700 dark:text-slate-100"
          />
          <button
            onClick={handleCustomSubmit}
            disabled={!customInput.trim()}
            className="px-3 py-2 bg-slate-800 dark:bg-blue-600 hover:bg-slate-700 dark:hover:bg-blue-500 disabled:bg-gray-300 text-white rounded-lg text-sm transition-colors"
          >
            确认
          </button>
        </div>
        {error && <p className="text-xs text-red-500 mt-1">{error}</p>}
      </div>

      <button
        onClick={handleSkip}
        className="w-full px-4 py-3 text-center text-sm text-gray-500 dark:text-slate-400 hover:bg-gray-50 dark:hover:bg-slate-700 transition-colors"
      >
        跳过（查询所有规格）
      </button>
    </div>
  );

  return (
    <>
      <button
        ref={buttonRef}
        onClick={() => setIsOpen(!isOpen)}
        disabled={!dosageForm}
        className={`w-full px-4 py-3 rounded-xl border text-left flex items-center justify-between transition-all ${
          !dosageForm
            ? "border-gray-100 dark:border-slate-700 bg-gray-50 dark:bg-slate-800/50 text-gray-300 cursor-not-allowed"
            : value
            ? "border-green-300 bg-green-50 dark:bg-green-900/20 dark:border-green-700"
            : "border-gray-200 dark:border-slate-600 bg-white dark:bg-slate-800 hover:border-blue-300"
        }`}
      >
        <div className="flex items-center gap-2">
          {value ? (
            <>
              <span className="text-green-600">✓</span>
              <span className="font-medium text-slate-800 dark:text-slate-100">{value.display_name}</span>
            </>
          ) : (
            <span className="text-gray-400 dark:text-slate-500">
              {dosageForm ? "选择规格（可选）" : "请先选择剂型"}
            </span>
          )}
        </div>
        {dosageForm && (
          <svg className={`w-5 h-5 text-gray-400 transition-transform ${isOpen ? "rotate-180" : ""}`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
          </svg>
        )}
      </button>

      {dropdownContent && createPortal(dropdownContent, document.body)}
    </>
  );
}
