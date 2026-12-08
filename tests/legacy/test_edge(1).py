import argparse
import os
import re
import time
import unicodedata

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.options import Options
from selenium.webdriver.edge.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from urllib.parse import quote
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment

try:
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont

    RICH_TEXT_AVAILABLE = True
except Exception:
    RICH_TEXT_AVAILABLE = False


def build_driver(edge_driver_path="", headless=False):
    """创建并返回 Edge 浏览器驱动"""
    options = Options()
    if headless:
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1600,1200")
    else:
        options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/135.0.0.0 Safari/537.36 Edg/135.0.0.0"
    )

    if edge_driver_path:
        driver = webdriver.Edge(service=Service(edge_driver_path), options=options)
    else:
        driver = webdriver.Edge(options=options)

    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {
            "source": """
Object.defineProperty(navigator, 'webdriver', {
    get: () => undefined
});
"""
        },
    )
    return driver


def wait_for_document_ready(driver, timeout=20):
    """等待页面基础加载完成"""
    WebDriverWait(driver, timeout).until(
        lambda d: d.execute_script("return document.readyState") == "complete"
    )


def wait_for_list_page(driver, timeout=20):
    """等待搜索结果页加载完成"""
    wait = WebDriverWait(driver, timeout)
    wait.until(
        lambda d: (
            "试验公示和查询" in (d.title or "")
            or len(
                d.find_elements(
                    By.XPATH,
                    "//a[@onclick='getDetail(this.id)' and "
                    "starts-with(normalize-space(text()), 'CTR')]"
                )
            )
            > 0
        )
    )
    time.sleep(2)


def wait_for_detail_loaded(driver, reg_no, timeout=20):
    """等待详情页加载完成"""
    wait = WebDriverWait(driver, timeout)
    wait.until(
        lambda d: (
            reg_no in d.find_element(By.TAG_NAME, "body").text
            or len(d.find_elements(By.CSS_SELECTOR, "table.searchDetailTable")) > 0
            or "基本信息" in d.find_element(By.TAG_NAME, "body").text
        )
    )
    time.sleep(1)


def expand_all_panels(driver):
    """展开详情页所有折叠面板"""
    toggles = driver.find_elements(By.CSS_SELECTOR, "a[data-toggle='collapse']")

    for toggle in toggles:
        try:
            href = toggle.get_attribute("href") or ""
            target_id = ""

            if "#" in href:
                target_id = href.split("#")[-1].strip()

            if not target_id:
                continue

            panel = driver.find_element(By.ID, target_id)
            panel_class = panel.get_attribute("class") or ""

            if "in" not in panel_class:
                driver.execute_script("arguments[0].click();", toggle)
                time.sleep(0.3)

        except Exception:
            continue


def normalize_text(value):
    """标准化空白字符"""
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


def get_value_by_label(driver, labels):
    """
    根据字段名获取详情页表格中的值
    labels 可以是一个字符串，也可以是字段名列表
    """
    if isinstance(labels, str):
        labels = [labels]

    for label in labels:
        xpaths = [
            f"//th[normalize-space()='{label}']/following-sibling::td[1]",
            f"//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
        ]

        for xpath in xpaths:
            elements = driver.find_elements(By.XPATH, xpath)
            for elem in elements:
                text = normalize_text(elem.text)
                if text:
                    return text

    return ""


def get_values_by_label(driver, labels):
    """
    根据字段名获取详情页表格中的多个值
    返回去重后的列表
    """
    if isinstance(labels, str):
        labels = [labels]

    values = []

    for label in labels:
        xpaths = [
            f"//th[normalize-space()='{label}']/following-sibling::td[1]",
            f"//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
        ]

        for xpath in xpaths:
            elements = driver.find_elements(By.XPATH, xpath)
            for elem in elements:
                text = normalize_text(elem.text)
                if text and text not in values:
                    values.append(text)

    return values


def get_panel_element_by_heading(driver, headings):
    """
    根据折叠面板标题获取面板元素
    headings 可以是字符串或列表
    """
    if isinstance(headings, str):
        headings = [headings]

    panels = driver.find_elements(By.XPATH, "//div[contains(@class, 'panel')]")
    for panel in panels:
        try:
            heading_text = normalize_text(
                panel.find_element(
                    By.XPATH, ".//div[contains(@class, 'panel-heading')]"
                ).text
            )
            if any(h in heading_text for h in headings):
                return panel
        except Exception:
            continue

    return None


def get_panel_text_by_heading(driver, headings):
    """根据折叠面板标题获取该面板正文文本"""
    panel = get_panel_element_by_heading(driver, headings)
    if panel is not None:
        return normalize_text(panel.text)
    return ""


def get_value_by_label_in_panel(driver, headings, labels):
    """在指定面板内根据字段名取值"""
    if isinstance(labels, str):
        labels = [labels]

    panel = get_panel_element_by_heading(driver, headings)
    if panel is None:
        return ""

    for label in labels:
        xpaths = [
            f".//th[normalize-space()='{label}']/following-sibling::td[1]",
            f".//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
        ]
        for xpath in xpaths:
            elements = panel.find_elements(By.XPATH, xpath)
            for elem in elements:
                text = normalize_text(elem.text)
                if text:
                    return text

    return ""


def get_values_by_label_in_panel(driver, headings, labels):
    """在指定面板内根据字段名取多个值"""
    if isinstance(labels, str):
        labels = [labels]

    panel = get_panel_element_by_heading(driver, headings)
    if panel is None:
        return []

    values = []

    for label in labels:
        xpaths = [
            f".//th[normalize-space()='{label}']/following-sibling::td[1]",
            f".//th[contains(normalize-space(), '{label}')]/following-sibling::td[1]",
        ]
        for xpath in xpaths:
            elements = panel.find_elements(By.XPATH, xpath)
            for elem in elements:
                text = normalize_text(elem.text)
                if text and text not in values:
                    values.append(text)

    return values


def clean_drug_name(value):
    """清洗药物名称，去掉曾用名等附加信息"""
    value = normalize_text(value)
    if not value:
        return ""

    for sep in ["曾用名:", "曾用名："]:
        if sep in value:
            value = value.split(sep)[0].strip()

    return value.strip()


def safe_filename(name):
    """清洗文件名中的非法字符"""
    name = re.sub(r'[\\/:*?"<>|]+', "_", name)
    return name.strip("_") or "临床试验公示结果"


def detect_trial_category(driver):
    """
    试验类别判断：
    1. 优先从“试验专业题目”判断
    2. 若无结果，再从“试验目的/研究目的”判断
    规则：
    - 同时出现空腹和餐后 -> 空腹/餐后
    - 只出现空腹 -> 空腹
    - 只出现餐后 -> 餐后
    - 都没有 -> 留空
    """
    text_sources = []

    professional_title = get_value_by_label(driver, ["试验专业题目", "专业题目"])
    if professional_title:
        text_sources.append(professional_title)

    purpose_panel_text = get_panel_text_by_heading(driver, ["试验目的", "研究目的"])
    if purpose_panel_text:
        text_sources.append(purpose_panel_text)

    purpose_value = get_value_by_label(driver, ["试验目的", "研究目的"])
    if purpose_value:
        text_sources.append(purpose_value)

    merged_text = normalize_text(" ".join(text_sources))
    merged_text = re.sub(r"\s+", "", merged_text)

    has_fasted = "空腹" in merged_text
    has_fed = "餐后" in merged_text

    if has_fasted and has_fed:
        return "空腹/餐后"
    if has_fasted:
        return "空腹"
    if has_fed:
        return "餐后"
    return ""


def detect_period(driver):
    """
    周期判断规则：
    1. 优先从“基本信息”整体内容中判断，若已直接显示 2/3/4 周期，则以直接显示为准
    2. 若未直接显示周期，可从“试验分组”中直接显示的周期判断
    3. 若仍未直接显示，再从“试验专业题目”“试验目的”“试验设计”相关内容判断：
       - 完全重复 -> 4周期
       - 部分重复 -> 3周期
       - 若前两者都没有，但出现交叉设计 -> 2周期
    """

    def normalize_for_match(text):
        return re.sub(r"\s+", "", text or "")

    def parse_direct_period(text):
        text = normalize_for_match(text)
        if not text:
            return ""

        four_period_keys = ["4周期", "四周期", "四个周期", "4个周期"]
        three_period_keys = ["3周期", "三周期", "三个周期", "3个周期"]
        two_period_keys = ["2周期", "二周期", "两周期", "两个周期", "2个周期"]

        if any(key in text for key in four_period_keys):
            return "4周期"
        if any(key in text for key in three_period_keys):
            return "3周期"
        if any(key in text for key in two_period_keys):
            return "2周期"

        return ""

    basic_info_text = get_panel_text_by_heading(driver, ["基本信息"])
    direct_period = parse_direct_period(basic_info_text)
    if direct_period:
        return direct_period

    group_text = get_panel_text_by_heading(driver, ["试验分组"])
    direct_period = parse_direct_period(group_text)
    if direct_period:
        return direct_period

    professional_title = get_value_by_label(driver, ["试验专业题目", "专业题目"])
    purpose_text = get_panel_text_by_heading(driver, ["试验目的", "研究目的"])
    purpose_value = get_value_by_label(driver, ["试验目的", "研究目的"])
    design_type = get_value_by_label(driver, ["试验设计类型", "设计类型", "研究设计类型"])
    design_panel_text = get_panel_text_by_heading(driver, ["试验设计", "研究设计"])

    combined_text = normalize_for_match(
        " ".join(
            [
                professional_title or "",
                purpose_text or "",
                purpose_value or "",
                design_type or "",
                design_panel_text or "",
            ]
        )
    )

    if "完全重复" in combined_text:
        return "4周期"
    if "部分重复" in combined_text:
        return "3周期"
    if "交叉设计" in combined_text:
        return "2周期"

    return ""


def extract_clinical_institutions(driver):
    """
    提取临床研究机构：
    从“主要研究者信息”中的“单位名称”提取
    多个机构用 ； 连接
    """
    values = get_values_by_label_in_panel(driver, ["主要研究者信息"], ["单位名称"])
    if not values:
        values = get_values_by_label(driver, ["单位名称"])

    unique_values = []
    for value in values:
        value = normalize_text(value)
        if value and value not in unique_values:
            unique_values.append(value)

    return "；".join(unique_values)


def extract_number_only(text):
    """
    只提取数字：
    - 优先提取“总”对应的数字
    - 若只有一个数字，返回该数字
    - 若包含国内/国外且有两个数字，返回两者之和
    - 若包含国内/国外且有三个及以上数字，优先取最后一个（通常是总数）
    - 其他情况返回空白
    """
    text = normalize_text(text)
    if not text:
        return ""

    compact = re.sub(r"\s+", "", text)

    total_patterns = [
        r"总[^0-9]{0,8}(\d+)",
        r"总人数[^0-9]{0,8}(\d+)",
        r"总例数[^0-9]{0,8}(\d+)",
    ]
    for pattern in total_patterns:
        match = re.search(pattern, compact)
        if match:
            return match.group(1)

    nums = re.findall(r"\d+", compact)
    if not nums:
        return ""
    if len(nums) == 1:
        return nums[0]

    if "国内" in compact or "国外" in compact:
        if len(nums) == 2:
            try:
                return str(int(nums[0]) + int(nums[1]))
            except Exception:
                return ""
        if len(nums) >= 3:
            return nums[-1]

    return ""


def extract_enrollment_info(driver):
    """
    提取计划入组人数和实际入组人数
    仅输出数字，不体现国内外；若无法明确得到数字则留空
    """
    planned_raw = get_value_by_label_in_panel(
        driver,
        ["试验人数"],
        ["目标入组人数", "计划入组人数"],
    )
    actual_raw = get_value_by_label_in_panel(
        driver,
        ["试验人数"],
        ["实际入组总人数", "实际入组人数"],
    )

    if not planned_raw:
        planned_raw = get_value_by_label(driver, ["目标入组人数", "计划入组人数"])
    if not actual_raw:
        actual_raw = get_value_by_label(driver, ["实际入组总人数", "实际入组人数"])

    planned = extract_number_only(planned_raw)
    actual = extract_number_only(actual_raw)

    return planned, actual


def extract_blood_sampling_duration(driver):
    """
    提取采血时长：
    从“主要终点指标及评价时间”摘取
    仅输出数字，不输出 小时 / h / H
    规则：
    - 若有范围，如 0-48小时，则取最大值 48
    - 若有多个时间点，如 1h、2h、4h、48h，则取最大值 48
    - 若无相关时间信息，则返回空白
    """
    text = get_value_by_label(driver, ["主要终点指标及评价时间"])
    if not text:
        return ""

    compact = re.sub(r"\s+", "", text)

    range_patterns = [
        r"(\d+(?:\.\d+)?)\s*[-~—至到]\s*(\d+(?:\.\d+)?)\s*(?:小时|h|H)",
        r"(\d+(?:\.\d+)?)(?:小时|h|H)\s*[-~—至到]\s*(\d+(?:\.\d+)?)(?:小时|h|H)",
    ]

    for pattern in range_patterns:
        matches = re.findall(pattern, compact)
        if matches:
            try:
                right_value = max(float(m[1]) for m in matches)
                if right_value.is_integer():
                    return str(int(right_value))
                return str(right_value)
            except Exception:
                pass

    time_matches = re.findall(r"(\d+(?:\.\d+)?)(?:小时|h|H)", compact)
    if not time_matches:
        return ""

    try:
        max_num = max(float(x) for x in time_matches)
        if max_num.is_integer():
            return str(int(max_num))
        return str(max_num)
    except Exception:
        return ""


def normalize_specification_text(text):
    """标准化规格文本，只保留数字、字母和符号，不保留中文。"""
    text = normalize_text(text)
    if not text:
        return ""

    replacements = str.maketrans({
        "（": "(",
        "）": ")",
        "【": "(",
        "】": ")",
        "［": "(",
        "］": ")",
        "｛": "(",
        "｝": ")",
        "，": ",",
        "：": ":",
        "；": ";",
        "＋": "+",
        "／": "/",
        "＊": "*",
        "×": "*",
        "－": "-",
    })
    text = text.translate(replacements)
    text = text.replace("μg", "ug").replace("μG", "ug")
    text = re.sub(r"[\u4e00-\u9fff]+", " ", text)
    text = re.sub(r"[^0-9A-Za-z%()+\-*/.,\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" ,:;")

    def add_space(match):
        number = match.group(1)
        unit = match.group(2).lower()
        unit_map = {
            "mg": "mg",
            "g": "g",
            "kg": "kg",
            "ug": "ug",
            "mcg": "mcg",
            "ng": "ng",
            "pg": "pg",
            "ml": "mL",
            "l": "L",
            "iu": "IU",
            "u": "U",
            "%": "%",
        }
        return f"{number} {unit_map.get(unit, unit)}"

    text = re.sub(
        r"(\d+(?:\.\d+)?)\s*(mg|kg|mcg|ug|ng|pg|g|ml|l|iu|u|%)\b",
        add_space,
        text,
        flags=re.I,
    )
    text = re.sub(r"\s*([/+*,-])\s*", r"\1", text)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    text = re.sub(r"\(\)", "", text)
    text = re.sub(r"[,+\-*/.:;]+$", "", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text


def find_specification_candidates(text):
    """从文本中提取规格候选，支持复杂格式。"""
    normalized = normalize_specification_text(text)
    if not normalized:
        return []

    pattern = re.compile(
        r"""
        (?ix)
        \d+(?:\.\d+)?\s*(?:mg|kg|mcg|ug|ng|pg|g|mL|L|IU|U|%)
        (?:
            \s*[+/]\s*\d+(?:\.\d+)?\s*(?:mg|kg|mcg|ug|ng|pg|g|mL|L|IU|U|%)
            | \s*\(\s*[A-Za-z0-9.%+\-/* ]+\s*\)
            | \s*\*\s*\d+(?:\.\d+)?
        )*
        """,
        flags=re.I | re.X,
    )

    matches = []
    for match in pattern.findall(normalized):
        value = normalize_specification_text(match)
        if value and value not in matches:
            matches.append(value)

    return matches


def extract_specification(driver):
    """从详情页中提取规格，优先使用“规格:”行。"""
    body_text = driver.find_element(By.TAG_NAME, "body").text
    lines = [normalize_text(line) for line in body_text.splitlines() if normalize_text(line)]

    specs = []
    for line in lines:
        if "规格" not in line:
            continue
        if "：" in line:
            candidate = line.split("：", 1)[1]
        elif ":" in line:
            candidate = line.split(":", 1)[1]
        else:
            candidate = line

        for value in find_specification_candidates(candidate):
            if value and value not in specs:
                specs.append(value)

    if specs:
        return " | ".join(specs)

    fallback_sources = [
        get_value_by_label(driver, ["药物名称", "药品名称", "试验药物名称", "研究药物名称"]),
        get_value_by_label(driver, ["试验专业题目", "专业题目"]),
        get_value_by_label(driver, ["试验通俗题目", "通俗题目"]),
    ]

    seen = []
    for source in fallback_sources:
        for value in find_specification_candidates(source or ""):
            if value and value not in seen:
                seen.append(value)

    return " | ".join(seen)


def collect_records_on_current_page(driver, page_num):
    """
    抓取当前页中的记录：
    - 登记号 reg_no
    - 对应元素 id（详情打开依赖这个 id）
    - 所属页码 page_num
    """
    links = driver.find_elements(
        By.XPATH,
        "//a[@onclick='getDetail(this.id)' and "
        "starts-with(normalize-space(text()), 'CTR')]"
    )

    records = []
    seen = set()

    for link in links:
        reg_no = link.text.strip()
        row_id = (link.get_attribute("id") or "").strip()

        if reg_no and row_id and reg_no not in seen:
            seen.add(reg_no)
            records.append(
                {
                    "reg_no": reg_no,
                    "row_id": row_id,
                    "page_num": page_num,
                }
            )

    return records


def get_page_signature(driver):
    """获取当前页签名，用于判断翻页后内容是否变化"""
    current_page = get_current_page(driver)
    records = driver.find_elements(
        By.XPATH,
        "//a[@onclick='getDetail(this.id)' and "
        "starts-with(normalize-space(text()), 'CTR')]"
    )

    reg_nos = []
    for item in records[:5]:
        text = item.text.strip()
        if text:
            reg_nos.append(text)

    if not reg_nos:
        return f"PAGE_{current_page}_EMPTY"

    return f"PAGE_{current_page}_" + "|".join(reg_nos)


def get_total_pages(driver):
    """
    从页面信息中获取总页数
    页面结构示例：
    当前第 <i>1</i> 页，共 <i>8</i> 页，共 <i>147</i> 条记录
    """
    try:
        i_tags = driver.find_elements(
            By.XPATH, "//div[contains(@class, 'pageInfo')]//i"
        )
        if len(i_tags) >= 2:
            total_pages = int(i_tags[1].text.strip())
            return total_pages
    except Exception:
        pass

    return 1


def get_current_page(driver):
    """获取当前页码"""
    try:
        elem = driver.find_element(
            By.XPATH, "//div[contains(@class, 'pageInfo')]//i[1]"
        )
        return int(elem.text.strip())
    except Exception:
        return None


def go_to_page(driver, page_num, timeout=20):
    """直接调用页面自带的 gotopage(page_num) 翻页"""
    current_page = get_current_page(driver)
    if current_page == page_num:
        return

    old_signature = get_page_signature(driver)
    driver.execute_script("gotopage(arguments[0]);", page_num)

    WebDriverWait(driver, timeout).until(
        lambda d: (
            get_current_page(d) == page_num
            and get_page_signature(d) != old_signature
        )
    )
    time.sleep(2)


def collect_all_records(driver, search_url):
    """遍历所有分页，收集全部记录"""
    all_records = []
    seen_reg_no = set()

    driver.get(search_url)
    wait_for_document_ready(driver)
    wait_for_list_page(driver)

    total_pages = get_total_pages(driver)
    print(f"检测到总页数：{total_pages}")

    for page_num in range(1, total_pages + 1):
        if page_num > 1:
            print(f"\n正在跳转到第 {page_num} 页...")
            go_to_page(driver, page_num)

        print(f"正在收集第 {page_num} 页记录...")

        current_records = collect_records_on_current_page(driver, page_num)
        print(f"第 {page_num} 页识别到 {len(current_records)} 条登记号记录")

        new_count = 0
        for item in current_records:
            reg_no = item["reg_no"]
            if reg_no not in seen_reg_no:
                seen_reg_no.add(reg_no)
                all_records.append(item)
                new_count += 1

        print(f"第 {page_num} 页新增 {new_count} 条记录，累计 {len(all_records)} 条")

    return all_records


def open_detail(driver, row_id, reg_no):
    """调用站点原有 JS：getDetail(row_id)，并处理新窗口 / 新标签页"""
    old_handles = driver.window_handles[:]
    old_count = len(old_handles)

    driver.execute_script("getDetail(arguments[0]);", row_id)
    time.sleep(2)

    new_handles = driver.window_handles[:]

    if len(new_handles) > old_count:
        new_handle = list(set(new_handles) - set(old_handles))[0]
        driver.switch_to.window(new_handle)
        wait_for_document_ready(driver, 20)
        wait_for_detail_loaded(driver, reg_no, 20)
        return "new_window"

    wait_for_document_ready(driver, 20)
    wait_for_detail_loaded(driver, reg_no, 20)
    return "same_window"


def close_detail_if_needed(driver, list_handle):
    """如果当前在详情新窗口，则关闭并切回列表页"""
    current_handle = driver.current_window_handle
    if current_handle != list_handle:
        driver.close()
        driver.switch_to.window(list_handle)
        time.sleep(1)


def get_user_input():
    """获取用户输入"""
    keyword = input("请输入药品名称：").strip()
    while not keyword:
        keyword = input("药品名称不能为空，请重新输入：").strip()

    max_records_input = input("请输入抓取条数（直接回车=全部）：").strip()

    if not max_records_input:
        max_records = None
    else:
        try:
            max_records = int(max_records_input)
            if max_records <= 0:
                print("输入条数小于等于 0，自动改为抓取全部。")
                max_records = None
        except ValueError:
            print("输入的条数不是数字，自动改为抓取全部。")
            max_records = None

    return keyword, max_records


def is_chinese_or_fullwidth(char):
    """判断字符是否适合使用中文字体"""
    code = ord(char)
    if 0x4E00 <= code <= 0x9FFF:
        return True
    if 0x3400 <= code <= 0x4DBF:
        return True
    if 0x3000 <= code <= 0x303F:
        return True
    if 0xFF00 <= code <= 0xFFEF:
        return True
    return False


def split_text_runs(text):
    """将文本拆分为中英文连续片段"""
    if not text:
        return []

    runs = []
    current = text[0]
    current_type = "zh" if is_chinese_or_fullwidth(text[0]) else "en"

    for char in text[1:]:
        char_type = "zh" if is_chinese_or_fullwidth(char) else "en"
        if char_type == current_type:
            current += char
        else:
            runs.append((current, current_type))
            current = char
            current_type = char_type

    runs.append((current, current_type))
    return runs


def write_mixed_font_cell(cell, value, bold=False, is_header=False):
    """
    单元格字体设置：
    - 中文：宋体
    - 英文和数字：Times New Roman
    - 字号：11
    - 首行加粗
    """
    value = "" if value is None else str(value)

    if not value:
        cell.value = ""
        cell.font = Font(name="Times New Roman", size=11, bold=bold)
    else:
        if RICH_TEXT_AVAILABLE:
            try:
                blocks = []
                for text_part, part_type in split_text_runs(value):
                    font_name = "宋体" if part_type == "zh" else "Times New Roman"
                    inline_font = InlineFont(rFont=font_name, sz=11, b=bold)
                    blocks.append(TextBlock(inline_font, text_part))
                cell.value = CellRichText(*blocks)
            except Exception:
                cell.value = value
                cell.font = Font(name="Times New Roman", size=11, bold=bold)
        else:
            cell.value = value
            cell.font = Font(name="Times New Roman", size=11, bold=bold)

    if is_header:
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    else:
        cell.alignment = Alignment(vertical="center", wrap_text=True)


def display_width(text):
    """
    估算显示宽度：
    - 中文/全角按 2
    - 其他按 1
    """
    text = "" if text is None else str(text)
    width = 0
    for char in text:
        if unicodedata.east_asian_width(char) in ("F", "W"):
            width += 2
        else:
            width += 1
    return width


def adjust_column_widths(ws, plain_rows):
    """根据内容自动调整列宽，尽量满足显示全部内容"""
    if not plain_rows:
        return

    max_col = max(len(row) for row in plain_rows)

    for col_idx in range(1, max_col + 1):
        max_width = 0
        for row in plain_rows:
            if col_idx - 1 < len(row):
                value = row[col_idx - 1]
                width = display_width(value)
                if width > max_width:
                    max_width = width

        adjusted = max_width + 2
        if adjusted < 10:
            adjusted = 10

        ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = adjusted


def log_message(message, progress_callback=None):
    if progress_callback is not None:
        progress_callback(str(message))
    else:
        print(message)


def run_task(
    keyword,
    max_records=None,
    edge_driver_path="",
    output_dir="",
    headless=False,
    progress_callback=None,
):
    search_url = (
        "https://www.chinadrugtrials.org.cn/"
        f"clinicaltrials.searchlist.dhtml?keywords={quote(keyword)}"
    )

    driver = build_driver(edge_driver_path=edge_driver_path, headless=headless)

    try:
        log_message("\n正在打开搜索页并收集全部分页记录...", progress_callback)
        all_records = collect_all_records(driver, search_url)

        total_found = len(all_records)
        log_message(f"\n分页收集完成，共识别到 {total_found} 条登记号记录", progress_callback)

        if not all_records:
            log_message("没有识别到登记号记录，请检查关键词或页面结构。", progress_callback)
            return None

        if max_records is None:
            target_records = all_records
            log_message("本次将抓取：全部结果", progress_callback)
        else:
            target_records = all_records[:max_records]
            log_message(f"本次将抓取：前 {len(target_records)} 条", progress_callback)

        wb = Workbook()
        ws = wb.active
        ws.title = "临床试验公示"

        headers = [
            "序号",
            "登记号",
            "药物名称",
            "规格",
            "申请人名称",
            "试验状态",
            "首次公示信息日期",
            "试验方案编号",
            "试验类别",
            "周期",
            "临床研究机构",
            "计划入组人数",
            "实际入组人数",
            "采血时长",
        ]

        plain_rows = [headers]

        for col_idx, header in enumerate(headers, start=1):
            write_mixed_font_cell(
                ws.cell(row=1, column=col_idx),
                header,
                bold=True,
                is_header=True,
            )

        driver.get(search_url)
        wait_for_document_ready(driver)
        wait_for_list_page(driver)
        list_handle = driver.current_window_handle

        success_count = 0
        fail_count = 0

        for i, item in enumerate(target_records, start=1):
            reg_no = item["reg_no"]
            row_id = item["row_id"]
            page_num = item["page_num"]

            log_message(f"\n正在处理第 {i} 条：{reg_no}", progress_callback)
            log_message(f"记录ID：{row_id}", progress_callback)
            log_message(f"所属页码：第 {page_num} 页", progress_callback)

            registration_no = ""
            drug_name = ""
            specification = ""
            applicant_name = ""
            trial_status = ""
            first_public_date = ""
            protocol_no = ""
            trial_category = ""
            period = ""
            clinical_institution = ""
            planned_enrollment = ""
            actual_enrollment = ""
            blood_sampling_duration = ""

            try:
                driver.switch_to.window(list_handle)
                driver.get(search_url)
                wait_for_document_ready(driver)
                wait_for_list_page(driver)

                if page_num > 1:
                    log_message(f"先跳转到第 {page_num} 页...", progress_callback)
                    go_to_page(driver, page_num)

                open_mode = open_detail(driver, row_id, reg_no)
                log_message(f"打开方式：{open_mode}", progress_callback)

                expand_all_panels(driver)
                time.sleep(1)

                registration_no = get_value_by_label(driver, ["登记号"])
                applicant_name = get_value_by_label(
                    driver, ["申请人名称", "申办者名称", "申请人"]
                )
                drug_name = clean_drug_name(
                    get_value_by_label(
                        driver,
                        ["药物名称", "药品名称", "试验药物名称", "研究药物名称"],
                    )
                )
                specification = extract_specification(driver)
                trial_status = get_value_by_label(driver, ["试验状态"])
                first_public_date = get_value_by_label(driver, ["首次公示信息日期"])
                protocol_no = get_value_by_label(driver, ["试验方案编号", "方案编号"])
                trial_category = detect_trial_category(driver)
                period = detect_period(driver)
                clinical_institution = extract_clinical_institutions(driver)
                planned_enrollment, actual_enrollment = extract_enrollment_info(driver)
                blood_sampling_duration = extract_blood_sampling_duration(driver)

                log_message(f"登记号：{registration_no}", progress_callback)
                log_message(f"药物名称：{drug_name}", progress_callback)
                log_message(f"规格：{specification}", progress_callback)
                log_message(f"申请人名称：{applicant_name}", progress_callback)
                log_message(f"试验状态：{trial_status}", progress_callback)
                log_message(f"首次公示信息日期：{first_public_date}", progress_callback)
                log_message(f"试验方案编号：{protocol_no}", progress_callback)
                log_message(f"试验类别：{trial_category}", progress_callback)
                log_message(f"周期：{period}", progress_callback)
                log_message(f"临床研究机构：{clinical_institution}", progress_callback)
                log_message(f"计划入组人数：{planned_enrollment}", progress_callback)
                log_message(f"实际入组人数：{actual_enrollment}", progress_callback)
                log_message(f"采血时长：{blood_sampling_duration}", progress_callback)

                success_count += 1

            except TimeoutException:
                fail_count += 1
                log_message("处理失败：详情页加载超时", progress_callback)

            except NoSuchElementException:
                fail_count += 1
                log_message("处理失败：未找到目标元素", progress_callback)

            except Exception as e:
                fail_count += 1
                log_message(f"处理失败：{type(e).__name__} - {str(e)}", progress_callback)

            finally:
                row_data = [
                    str(i),
                    registration_no if registration_no else reg_no,
                    drug_name,
                    specification,
                    applicant_name,
                    trial_status,
                    first_public_date,
                    protocol_no,
                    trial_category,
                    period,
                    clinical_institution,
                    planned_enrollment,
                    actual_enrollment,
                    blood_sampling_duration,
                ]

                plain_rows.append(row_data)
                row_num = len(plain_rows)

                for col_idx, value in enumerate(row_data, start=1):
                    write_mixed_font_cell(
                        ws.cell(row=row_num, column=col_idx),
                        value,
                        bold=False,
                        is_header=False,
                    )

                try:
                    close_detail_if_needed(driver, list_handle)
                except Exception:
                    pass

        adjust_column_widths(ws, plain_rows)

        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
            file_name = os.path.join(
                output_dir,
                f"{safe_filename(keyword)}_临床试验公示_详情提取.xlsx",
            )
        else:
            file_name = f"{safe_filename(keyword)}_临床试验公示_详情提取.xlsx"

        wb.save(file_name)

        log_message("\n==============================", progress_callback)
        log_message(f"处理完成，共 {len(target_records)} 条", progress_callback)
        log_message(f"成功：{success_count} 条", progress_callback)
        log_message(f"失败：{fail_count} 条", progress_callback)
        log_message(f"结果已保存到：{file_name}", progress_callback)
        log_message("==============================", progress_callback)

        return file_name

    finally:
        driver.quit()


def parse_args():
    parser = argparse.ArgumentParser(description="中国药物临床试验公示详情抓取工具")
    parser.add_argument("--keyword", default="", help="药品关键词")
    parser.add_argument("--max-records", type=int, default=None, help="最多抓取条数，留空表示全部")
    parser.add_argument("--edge-driver-path", default="", help="msedgedriver.exe 路径")
    parser.add_argument("--output-dir", default="", help="Excel 输出目录")
    parser.add_argument("--headless", action="store_true", help="无头模式运行")
    return parser.parse_args()


def main():
    args = parse_args()
    if args.keyword:
        keyword = args.keyword.strip()
        max_records = args.max_records
    else:
        keyword, max_records = get_user_input()

    run_task(
        keyword=keyword,
        max_records=max_records,
        edge_driver_path=args.edge_driver_path,
        output_dir=args.output_dir,
        headless=args.headless,
    )


if __name__ == "__main__":
    main()
