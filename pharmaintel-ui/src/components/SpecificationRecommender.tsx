import React, { useMemo, useState, useRef, useEffect, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { DrugMapping } from '../data/drugMappings';
import { 
  SpecificationOption, 
  getRecommendedSpecifications, 
  dosageFormMap,
  formatSpecificationBilingual 
} from '../data/drugSpecRecommendations';

interface SpecificationRecommenderProps {
  drug: DrugMapping | null;
  dosageForm: string;
  value: string;
  onChange: (value: string, spec: SpecificationOption | null) => void;
  onSpecSelect?: (spec: SpecificationOption) => void;
  className?: string;
  disabled?: boolean;
}

const SpecificationRecommender: React.FC<SpecificationRecommenderProps> = ({
  drug,
  dosageForm,
  value,
  onChange,
  onSpecSelect,
  className = '',
  disabled = false
}) => {
  const [showDropdown, setShowDropdown] = useState(false);
  const [customInput, setCustomInput] = useState('');
  const [dropdownPosition, setDropdownPosition] = useState({ top: 0, left: 0, width: 0 });
  const buttonRef = useRef<HTMLButtonElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setCustomInput('');
    setShowDropdown(false);
  }, [drug?.id, dosageForm]);

  const updatePosition = useCallback(() => {
    if (buttonRef.current) {
      const rect = buttonRef.current.getBoundingClientRect();
      setDropdownPosition({
        top: rect.bottom + window.scrollY + 4,
        left: rect.left + window.scrollX,
        width: Math.max(rect.width, 280)
      });
    }
  }, []);

  useEffect(() => {
    if (showDropdown) {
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
  }, [showDropdown, updatePosition]);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        dropdownRef.current && !dropdownRef.current.contains(event.target as Node) &&
        buttonRef.current && !buttonRef.current.contains(event.target as Node)
      ) {
        setShowDropdown(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const recommendations = useMemo(() => {
    if (!drug) return [];
    return getRecommendedSpecifications(drug, dosageForm, 10);
  }, [drug, dosageForm]);

  const handleSpecSelect = (spec: SpecificationOption) => {
    onChange(formatSpecificationBilingual(spec), spec);
    setShowDropdown(false);
    onSpecSelect?.(spec);
  };

  const handleCustomInput = (inputValue: string) => {
    setCustomInput(inputValue);
    onChange(inputValue, null);
  };

  const handleCustomSubmit = () => {
    if (customInput.trim()) {
      onChange(customInput.trim(), null);
      setShowDropdown(false);
    }
  };

  if (!drug) {
    return (
      <div className={`${className}`}>
        <div className="px-4 py-3 bg-gray-50 dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700">
          <p className="text-sm text-gray-500 dark:text-gray-400">
            请先选择药品以获取规格推荐
          </p>
        </div>
      </div>
    );
  }

  const dropdownContent = showDropdown && (
    <div 
      ref={dropdownRef}
      className="fixed z-[9999] bg-white dark:bg-gray-800 
                  border border-gray-200 dark:border-gray-700 rounded-lg shadow-2xl
                  max-h-96 overflow-y-auto animate-slideDown"
      style={{
        top: dropdownPosition.top,
        left: dropdownPosition.left,
        width: dropdownPosition.width
      }}
    >
      {recommendations.length > 0 ? (
        <>
          <div className="px-3 py-2 bg-gray-50 dark:bg-gray-900/50 border-b border-gray-200 dark:border-gray-700">
            <p className="text-xs font-medium text-gray-600 dark:text-gray-400">
              推荐规格 ({recommendations.length})
            </p>
          </div>
          
          <div className="divide-y divide-gray-100 dark:divide-gray-700">
            {recommendations.map((spec, index) => (
              <div
                key={spec.id}
                onClick={() => handleSpecSelect(spec)}
                className="px-4 py-3 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-700/50
                           transition-colors duration-150"
              >
                <div className="flex items-center justify-between">
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-base font-medium text-gray-900 dark:text-white">
                        {spec.specZh}
                      </span>
                      <span className="text-sm text-gray-500 dark:text-gray-400">
                        ({spec.specEn})
                      </span>
                      {spec.commonUse && (
                        <span className="text-xs px-1.5 py-0.5 bg-green-100 dark:bg-green-900/50 
                                       text-green-700 dark:text-green-300 rounded">
                          常用
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2 mt-1">
                      <span className="text-xs text-gray-500 dark:text-gray-400">
                        {dosageFormMap[spec.dosageForm] || spec.dosageForm}
                      </span>
                      <span className="text-xs text-gray-400">•</span>
                      <span className="text-xs text-gray-500 dark:text-gray-400">
                        {spec.frequency}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-1">
                    <div className="flex items-center">
                      {[1, 2, 3, 4, 5].map(star => (
                        <svg
                          key={star}
                          className={`w-3 h-3 ${
                            star <= Math.round(spec.popularity / 20)
                              ? 'text-yellow-400'
                              : 'text-gray-300 dark:text-gray-600'
                          }`}
                          fill="currentColor"
                          viewBox="0 0 20 20"
                        >
                          <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                        </svg>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="px-4 py-3 text-center text-gray-500 dark:text-gray-400">
          <p className="text-sm">暂无推荐规格</p>
        </div>
      )}

      <div className="border-t border-gray-200 dark:border-gray-700 p-3 bg-gray-50 dark:bg-gray-900/50">
        <p className="text-xs text-gray-500 dark:text-gray-400 mb-2">
          或手动输入规格：
        </p>
        <div className="flex gap-2">
          <input
            type="text"
            value={customInput}
            onChange={(e) => handleCustomInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                e.stopPropagation();
                handleCustomSubmit();
              }
            }}
            placeholder="例如：50mg 片剂"
            className="flex-1 px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 
                     rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500
                     dark:bg-gray-700 dark:text-white"
          />
          <button
            type="button"
            onClick={handleCustomSubmit}
            className="px-4 py-2 text-sm font-medium text-white bg-blue-600 
                     rounded-md hover:bg-blue-700 focus:outline-none focus:ring-2 
                     focus:ring-blue-500 transition-colors duration-150"
          >
            确认
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className={className}>
      <div className="relative">
        <button
          ref={buttonRef}
          type="button"
          onClick={() => !disabled && setShowDropdown(!showDropdown)}
          disabled={disabled}
          className="w-full px-4 py-3 text-left bg-white dark:bg-gray-800 
                     border border-gray-300 dark:border-gray-600 rounded-lg
                     focus:outline-none focus:ring-2 focus:ring-blue-500
                     disabled:opacity-50 disabled:cursor-not-allowed
                     transition-all duration-200"
        >
          <div className="flex items-center justify-between">
            <div className="flex-1 min-w-0">
              {value ? (
                <span className="text-gray-900 dark:text-white">{value}</span>
              ) : (
                <span className="text-gray-400 dark:text-gray-500">
                  选择或输入规格
                </span>
              )}
            </div>
            <svg 
              className={`w-5 h-5 text-gray-400 transition-transform duration-200 ${
                showDropdown ? 'rotate-180' : ''
              }`}
              fill="none" 
              stroke="currentColor" 
              viewBox="0 0 24 24"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
            </svg>
          </div>
        </button>

        {dropdownContent && createPortal(dropdownContent, document.body)}
      </div>

      {drug && recommendations.length > 0 && (
        <div className="mt-2 flex items-center gap-2 text-xs text-gray-500 dark:text-gray-400">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} 
                  d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <span>
            基于「{drug.nameZh}」和所选剂型的智能推荐
          </span>
        </div>
      )}
    </div>
  );
};

export default SpecificationRecommender;
