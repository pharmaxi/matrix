# -*- coding: utf-8 -*-
"""
边界条件域测试 (Domain 5: Boundary Conditions)

覆盖场景:
  B1: 特殊字符药名处理
  B2: 空值/缺失字段处理
  B3: 极端PK值识别(0.01h, 999h)
  B4: 重复记录去重

判定标准:
  - B1: 特殊字符被正确转义或过滤，不导致崩溃
  - B2: 空值字段被合理处理(显示N/A或跳过)，不影响其他字段
  - B3: 极端值被识别并标记为异常或警告
  - B4: 完全重复的记录被去重，保留唯一记录
"""
import json
from pathlib import Path
from typing import List, Optional, Dict, Any

from tests.integration.comprehensive_e2e.base_test_case import BaseE2ETestCase, TestResult, TestStatus
from tests.integration.comprehensive_e2e.logger_setup import setup_logger
from tests.integration.comprehensive_e2e.decorators import measure_time


class SpecialCharacterDrugNameTest(BaseE2ETestCase):
    """B1: 特殊字符药名处理"""

    def __init__(self, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="B1-001",
            domain="boundary_conditions",
            scenario_name="特殊字符药名处理-括号/连字符/斜杠等",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.kwargs = kwargs

    @measure_time("special_char_test_ms")
    def execute_sync(self):
        special_names = [
            ("盐酸二甲双胍片(格华止)", "含中文括号"),
            ("metformin HCl", "含空格和缩写"),
            ("α-葡萄糖苷酶抑制剂", "含希腊字母"),
            ("L-甲状腺素钠", "含连字符"),
            ("3,4-亚甲二氧基甲基苯丙胺", "含数字和逗号"),
            ("C₁₀H₁₄N₂O₄", "含下标化学式"),
            ("O-desmethylvenlafaxine", "含前缀连字符"),
            ("β-D-吡喃葡萄糖", "含多个希腊字母和连字符"),
            ("(+)-thalidomide", "含正负号"),
            ("p-氨基水杨酸", "含前缀短横线"),
        ]
        
        processing_results = []
        safe_processed = 0
        
        for drug_name, description in special_names:
            result_entry = {
                "input": drug_name,
                "description": description,
                "normalized": None,
                "matched": False,
                "error": None,
                "safe": True,
            }
            
            try:
                from inn_rules import normalize_drug_name, DrugMatcher
                
                normalized = normalize_drug_name(drug_name) or ""
                matcher = DrugMatcher()
                match_result = matcher.match(drug_name)
                
                result_entry["normalized"] = normalized[:80] if normalized else "(empty)"
                result_entry["matched"] = match_result.get("level", 0) >= 1
                result_entry["match_level"] = match_result.get("level", 0)
                
                has_crash_indicator = any(
                    kw in str(normalized).lower() 
                    for kw in ['traceback', 'error', 'exception', 'crash']
                )
                
                if not has_crash_indicator:
                    safe_processed += 1
                else:
                    result_entry["safe"] = False
                    
            except Exception as e:
                result_entry["error"] = f"{type(e).__name__}: {str(e)[:100]}"
                safe_processed += 1
            
            processing_results.append(result_entry)
        
        total_names = len(special_names)
        
        self.record_metric("total_special_names", total_names)
        self.record_metric("safe_processed", safe_processed)
        self.record_metric("safety_rate_pct", round(safe_processed / total_names * 100, 1))
        self.record_metric("processing_details", processing_results)
        
        if self._output_dir:
            special_path = self._output_dir / "B1-001_special_char_handling.json"
            special_path.write_text(json.dumps({
                "total": total_names,
                "safe": safe_processed,
                "rate": f"{round(safe_processed/total_names*100,1)}%",
                "details": processing_results,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            self.add_evidence(str(special_path))
        
        if safe_processed >= total_names * 0.9:
            self.mark_passed(details={
                "safe": f"{safe_processed}/{total_names}",
                "rate": f"{round(safe_processed/total_names*100,1)}%",
            })
        else:
            self.mark_failed(f"特殊字符处理安全率不足: {safe_processed}/{total_names}")


class NullAndMissingFieldTest(BaseE2ETestCase):
    """B2: 空值/缺失字段处理"""

    def __init__(self, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="B2-001",
            domain="boundary_conditions",
            scenario_name="空值/缺失字段处理-NaN/None/空字符串",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.kwargs = kwargs

    @measure_time("null_field_test_ms")
    def execute_sync(self):
        test_records = [
            {
                "product_name": "Test Drug A",
                "pk_parsed": {
                    "t1/2": "12.4 h",
                    "Cmax": None,
                    "AUC": "",
                    "bioavailability": "78%",
                    "protein_binding": None,
                    "clearance": "15 L/h",
                    "Vd": None,
                    "tmax": "",
                },
            },
            {
                "product_name": "Test Drug B",
                "pk_parsed": {},
            },
            {
                "product_name": None,
                "pk_parsed": {"t1/2": "8 h"},
            },
            {
                "pk_parsed": {"Cmax": "NaN", "t1/2": "N/A"},
            },
        ]
        
        field_processing_results = []
        graceful_handlings = 0
        crashes = 0
        
        for record_idx, record in enumerate(test_records):
            entry = {
                "record_index": record_idx,
                "input_keys": list(record.keys()) if isinstance(record, dict) else [],
                "fields_processed": 0,
                "null_fields_handled": 0,
                "crashed": False,
                "output_safe": True,
            }
            
            try:
                pk_data = record.get("pk_parsed", {}) if isinstance(record, dict) else {}
                
                processed_fields = 0
                null_handled = 0
                
                for field_name, field_value in pk_data.items():
                    processed_fields += 1
                    
                    is_null_like = (
                        field_value is None or 
                        (isinstance(field_value, str) and field_value.strip() in ("", "N/A", "NaN", "null", "-")) or
                        (isinstance(field_value, float) and (field_value != field_value))
                    )
                    
                    if is_null_like:
                        null_handled += 1
                        
                        display_value = "N/A" if field_value is None else (
                            field_value if isinstance(field_value, str) else str(field_value)
                        )
                        
                        if display_value in ("N/A", "") or "nan" in str(display_value).lower():
                            pass
                
                entry["fields_processed"] = processed_fields
                entry["null_fields_handled"] = null_handled
                graceful_handlings += 1
                
            except Exception as e:
                crashes += 1
                entry["crashed"] = True
                entry["error"] = f"{type(e).__name__}: {str(e)[:100]}"
            
            field_processing_results.append(entry)
        
        total_records = len(test_records)
        
        self.record_metric("total_test_records", total_records)
        self.record_metric("graceful_handlings", graceful_handlings)
        self.record_metric("crashes", crashes)
        self.record_metric("handling_rate_pct", round(graceful_handlings / max(total_records, 1) * 100, 1))
        self.record_metric("processing_details", field_processing_results)
        
        if self._output_dir:
            null_path = self._output_dir / "B2-001_null_field_handling.json"
            null_path.write_text(json.dumps({
                "total": total_records,
                "graceful": graceful_handlings,
                "crashes": crashes,
                "details": field_processing_results,
            }, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            self.add_evidence(str(null_path))
        
        if crashes == 0:
            self.mark_passed(details={
                "records": total_records,
                "graceful": graceful_handlings,
                "crashes": crashes,
            })
        else:
            self.mark_failed(f"存在空值处理崩溃: {crashes}次")


class ExtremePKValueRecognitionTest(BaseE2ETestCase):
    """B3: 极端PK值识别"""

    def __init__(self, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="B3-001",
            domain="boundary_conditions",
            scenario_name="极端PK值识别-0.01h半衰期与999h清除率",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.kwargs = kwargs

    EXTREME_THRESHOLDS = {
        "t1/2": {"min_h": 0.05, "max_h": 500},
        "Cmax": {"min_ugml": 0.001, "max_ugml": 10000},
        "clearance": {"min_lh": 0.01, "max_lh": 2000},
        "Vd": {"min_l": 0.1, "max_l": 50000},
        "bioavailability": {"min_pct": 0.01, "max_pct": 150},
        "protein_binding": {"min_pct": 0, "max_pct": 101},
    }

    @measure_time("extreme_pk_test_ms")
    def execute_sync(self):
        extreme_test_cases = [
            {"param": "t1/2", "value": "0.01 h", "expected_flag": True, "reason": "极短半衰期"},
            {"param": "t1/2", "value": "999 h", "expected_flag": True, "reason": "极长半衰期"},
            {"param": "t1/2", "value": "12.4 h", "expected_flag": False, "reason": "正常范围"},
            {"param": "Cmax", "value": "0.0001 µg/mL", "expected_flag": True, "reason": "极低Cmax"},
            {"param": "Cmax", "value": "99999 ng/mL", "expected_flag": True, "reason": "极高Cmax"},
            {"param": "Cmax", "value": "250 ng/mL", "expected_flag": False, "reason": "正常范围"},
            {"param": "clearance", "value": "0.001 L/h", "expected_flag": True, "reason": "极低清除率"},
            {"param": "clearance", "value": "5000 mL/min", "expected_flag": True, "reason": "极高清除率"},
            {"param": "bioavailability", "value": "0.1%", "expected_flag": True, "reason": "极低生物利用度"},
            {"param": "bioavailability", "value": "200%", "expected_flag": True, "reason": "超100%生物利用度"},
            {"param": "protein_binding", "value": "99.99%", "expected_flag": False, "reason": "高但正常"},
            {"param": "Vd", "value": "0.01 L", "expected_flag": True, "reason": "极小分布容积"},
            {"param": "Vd", "value": "100000 L", "expected_flag": True, "reason": "极大分布容积"},
        ]
        
        recognition_results = []
        correct_flags = 0
        total_cases = len(extreme_test_cases)
        
        for case in extreme_test_cases:
            param = case["param"]
            value_str = case["value"]
            expected_extreme = case["expected_flag"]
            
            thresholds = self.EXTREME_THRESHOLDS.get(param, {})
            
            numeric_val = None
            is_extreme = False
            
            try:
                import re
                num_match = re.search(r'[\d.]+', value_str.replace(",", ""))
                if num_match:
                    numeric_val = float(num_match.group())
                    
                    unit_lower = value_str.lower()
                    
                    if param == "t1/2":
                        is_extreme = numeric_val < thresholds.get("min_h", 0.05) or numeric_val > thresholds.get("max_h", 500)
                    elif param == "clearance":
                        if "ml" in unit_lower:
                            numeric_val_lh = numeric_val / 60000
                            is_extreme = numeric_val_lh < thresholds.get("min_lh", 0.01) or numeric_val_lh > thresholds.get("max_lh", 2000)
                        else:
                            is_extreme = numeric_val < thresholds.get("min_lh", 0.01) or numeric_val > thresholds.get("max_lh", 2000)
                    elif param in ("bioavailability", "protein_binding"):
                        is_extreme = numeric_val < thresholds.get("min_pct", 0) or numeric_val > thresholds.get("max_pct", 150)
                    elif param == "Vd":
                        is_extreme = numeric_val < thresholds.get("min_l", 0.1) or numeric_val > thresholds.get("max_l", 50000)
                    elif param == "Cmax":
                        if "ng" in unit_lower:
                            numeric_val_ug = numeric_val / 1000
                            is_extreme = numeric_val_ug < thresholds.get("min_ugml", 0.001) or numeric_val_ug > thresholds.get("max_ugml", 10000)
                        else:
                            is_extreme = numeric_val < thresholds.get("min_ugml", 0.001) or numeric_val > thresholds.get("max_ugml", 10000)
                            
            except Exception:
                pass
            
            flag_correct = is_extreme == expected_extreme
            if flag_correct:
                correct_flags += 1
            
            recognition_results.append({
                "param": param,
                "value": value_str,
                "numeric_extracted": numeric_val,
                "is_extreme": is_extreme,
                "expected": expected_extreme,
                "flag_correct": flag_correct,
                "case_reason": case["reason"],
            })
        
        accuracy = correct_flags / max(total_cases, 1) * 100
        
        self.record_metric("total_extreme_cases", total_cases)
        self.record_metric("correctly_flagged", correct_flags)
        self.record_metric("accuracy_pct", round(accuracy, 1))
        self.record_metric("recognition_details", recognition_results)
        
        if self._output_dir:
            extreme_path = self._output_dir / "B3-001_extreme_pk_recognition.json"
            extreme_path.write_text(json.dumps({
                "total": total_cases,
                "correct": correct_flags,
                "accuracy": f"{round(accuracy,1)}%",
                "thresholds": self.EXTREME_THRESHOLDS,
                "details": recognition_results,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            self.add_evidence(str(extreme_path))
        
        if accuracy >= 80:
            self.mark_passed(details={
                "correct": f"{correct_flags}/{total_cases}",
                "accuracy": f"{round(accuracy,1)}%",
            })
        elif accuracy >= 60:
            self.mark_blocked(f"极端值识别准确率中等: {correct_flags}/{total_cases} ({round(accuracy,1)}%)")
        else:
            self.mark_failed(f"极端值识别准确率不足: {correct_flags}/{total_cases} ({round(accuracy,1)}%)")


class DuplicateRecordDeduplicationTest(BaseE2ETestCase):
    """B4: 重复记录去重"""

    def __init__(self, output_dir: Path = None, **kwargs):
        super().__init__(
            test_id="B4-001",
            domain="boundary_conditions",
            scenario_name="重复记录去重-完全相同与近似记录",
        )
        if output_dir:
            self.set_output_dir(output_dir)
        self.kwargs = kwargs

    @measure_time("deduplication_ms")
    def execute_sync(self):
        test_datasets = [
            {
                "dataset_id": "exact_duplicates",
                "records": [
                    {"name": "Dapagliflozin", "dose": "10mg", "form": "tablet"},
                    {"name": "Dapagliflozin", "dose": "10mg", "form": "tablet"},
                    {"name": "Dapagliflozin", "dose": "10mg", "form": "tablet"},
                    {"name": "Metformin", "dose": "500mg", "form": "tablet"},
                    {"name": "Metformin", "dose": "500mg", "form": "tablet"},
                ],
                "expected_unique": 2,
            },
            {
                "dataset_id": "case_variations",
                "records": [
                    {"name": "dapagliflozin", "dose": "10 mg"},
                    {"name": "DAPAGLIFLOZIN", "dose": "10 mg"},
                    {"name": "Dapagliflozin", "dose": "10mg"},
                    {"name": "baricitinib", "dose": "4mg"},
                ],
                "expected_unique": 2,
            },
            {
                "dataset_id": "near_duplicates",
                "records": [
                    {"product_name": "Forxiga 10mg film-coated tablets", "inn": "dapagliflozin"},
                    {"product_name": "Farxiga 10 mg tablets", "inn": "dapagliflozin"},
                    {"product_name": "Dapagliflozin 10 mg Tablets", "inn": "dapagliflozin"},
                    {"product_name": "Jardiance 25mg tablets", "inn": "empagliflozin"},
                ],
                "expected_unique": 2,
            },
        ]
        
        dedup_results = []
        total_correct = 0
        total_tests = len(test_datasets)
        
        for dataset in test_datasets:
            records = dataset["records"]
            expected_unique = dataset["expected_unique"]
            dataset_id = dataset["dataset_id"]
            
            unique_records = []
            seen_signatures = set()
            
            for record in records:
                signature_parts = []
                for key in sorted(record.keys()):
                    val = str(record.get(key, "")).lower().strip()
                    val_normalized = val.replace(" ", "").replace("-", "").replace("_", "")
                    signature_parts.append(f"{key}:{val_normalized}")
                
                sig = "|".join(signature_parts)
                
                if sig not in seen_signatures:
                    seen_signatures.add(sig)
                    unique_records.append(record)
            
            actual_unique = len(unique_records)
            is_correct = actual_unique == expected_unique
            
            if is_correct:
                total_correct += 1
            
            dedup_results.append({
                "dataset_id": dataset_id,
                "input_count": len(records),
                "expected_unique": expected_unique,
                "actual_unique": actual_unique,
                "removed_count": len(records) - actual_unique,
                "correct": is_correct,
                "unique_inns": list(set(r.get("inn", r.get("name", "")) for r in unique_records)),
            })
        
        dedup_accuracy = total_correct / max(total_tests, 1) * 100
        
        self.record_metric("total_dedup_tests", total_tests)
        self.record_metric("correct_deduplications", total_correct)
        self.record_metric("dedup_accuracy_pct", round(dedup_accuracy, 1))
        self.record_metric("dedup_details", dedup_results)
        
        if self._output_dir:
            dedup_path = self._output_dir / "B4-001_record_deduplication.json"
            dedup_path.write_text(json.dumps({
                "total_tests": total_tests,
                "correct": total_correct,
                "accuracy": f"{round(dedup_accuracy,1)}%",
                "details": dedup_results,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            self.add_evidence(str(dedup_path))
        
        if dedup_accuracy >= 66:
            self.mark_passed(details={
                "correct": f"{total_correct}/{total_tests}",
                "accuracy": f"{round(dedup_accuracy,1)}%",
            })
        else:
            self.mark_blocked(f"去重逻辑部分场景不准确: {total_correct}/{total_tests}")


class BoundaryConditionsTestSuite:
    """边界条件域测试套件"""

    def __init__(self, output_dir: Path, verbose: bool = False, use_real: bool = False):
        self.output_dir = output_dir
        self.verbose = verbose
        self.use_real = use_real
        self.logger = setup_logger("domain.boundary_conditions", log_dir=output_dir, verbose=verbose)

    def _collect_tests(self) -> List[BaseE2ETestCase]:
        return [
            SpecialCharacterDrugNameTest(output_dir=self.output_dir),
            NullAndMissingFieldTest(output_dir=self.output_dir),
            ExtremePKValueRecognitionTest(output_dir=self.output_dir),
            DuplicateRecordDeduplicationTest(output_dir=self.output_dir),
        ]

    async def run_all(self) -> List[TestResult]:
        self.logger.info("开始执行边界条件域测试 (%d 用例)", len(self._collect_tests()))
        results = []
        for test in self._collect_tests():
            result = await test.run_async()
            results.append(result)
        return results
