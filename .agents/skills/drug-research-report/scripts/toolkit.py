#!/usr/bin/env python3
"""Drug-research plan, candidate literature retrieval and evidence-bound draft export.
No regulator scraper, LLM service, scientific verifier or approval engine is implied.
"""
from __future__ import annotations
import argparse
import csv
from contextlib import ExitStack
import json
import os
import re
import sys
import time
import zipfile
import tempfile
import threading
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ('FDA', 'EMA', 'PMDA', 'NMPA_CDE', 'HealthCanada', 'PubMed')
STATES = {'not_searched', 'searched_hits', 'searched_no_hits', 'partial', 'access_failed'}
TOPICS = {
    'PK_ADME': 'pharmacokinetics[MeSH Terms] OR pharmacokinetic*[Title/Abstract] OR bioavailability[Title/Abstract] OR absorption[Title/Abstract] OR metabolism[Title/Abstract] OR excretion[Title/Abstract]',
    'BE_relative_BA': 'bioequivalence[Title/Abstract] OR bioequivalent[Title/Abstract] OR "relative bioavailability"[Title/Abstract]',
    'food_administration': '"food effect"[Title/Abstract] OR fed[Title/Abstract] OR fasting[Title/Abstract] OR "high fat"[Title/Abstract] OR administration[Title/Abstract] OR crush*[Title/Abstract] OR sprinkle[Title/Abstract]',
    'DDI': '"drug interactions"[MeSH Terms] OR interaction*[Title/Abstract] OR CYP[Title/Abstract] OR "cytochrome P450"[Title/Abstract] OR transporter*[Title/Abstract] OR inhibitor*[Title/Abstract] OR inducer*[Title/Abstract]',
    'bioanalysis': 'bioanalytical[Title/Abstract] OR "LC-MS/MS"[Title/Abstract] OR "mass spectrometry"[Title/Abstract] OR assay[Title/Abstract] OR stability[Title/Abstract]',
    'safety': 'safety[Title/Abstract] OR tolerability[Title/Abstract] OR "adverse event"[Title/Abstract] OR "adverse events"[Title/Abstract] OR bleeding[Title/Abstract] OR hemorrhage[Title/Abstract] OR QT[Title/Abstract] OR hypotension[Title/Abstract]',
    'special_populations': '"renal impairment"[Title/Abstract] OR "hepatic impairment"[Title/Abstract] OR elderly[Title/Abstract] OR ethnic*[Title/Abstract] OR sex[Title/Abstract] OR pediatric*[Title/Abstract] OR paediatric*[Title/Abstract]',
    'formulation_model': 'formulation[Title/Abstract] OR dissolution[Title/Abstract] OR BCS[Title/Abstract] OR PBPK[Title/Abstract] OR IVIVC[Title/Abstract]',
    'efficacy_background': 'efficacy[Title/Abstract] OR "clinical trial"[Publication Type] OR "systematic review"[Publication Type] OR review[Publication Type]',
}

def load(path: str | Path) -> dict:
    with Path(path).open(encoding='utf-8-sig') as f:
        return json.load(f)

def save(path: str | Path, data: object) -> None:
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def safe_http(url: str) -> bool:
    try:
        p = urlparse(url)
        return p.scheme in ('http', 'https') and bool(p.hostname) and not p.username and not p.password
    except (ValueError, TypeError, AttributeError):
        return False

def make_plan(drug: str, aliases: list[str], *, verified_names: list[str] | None = None,
              mesh_terms: list[str] | None = None, identity_sources: list[str] | None = None) -> dict:
    """One query plan. Caller-confirmed names/MeSH are explicit, never inferred from input."""
    names = list(dict.fromkeys(x.strip() for x in (verified_names if verified_names is not None else [drug] + aliases) if x.strip()))
    if not names or any('"' in n or '\n' in n or '[' in n or ']' in n for n in names):
        raise ValueError('药名不能为空或含查询控制符；复杂检索请使用pubmed --query。')
    mesh_terms = list(dict.fromkeys(mesh_terms or []))
    if mesh_terms and (verified_names is None or not identity_sources):
        raise ValueError('MeSH必须与显式已核实名称及其来源一起提供；不自动核实术语。')
    if any(not x.strip() or any(c in x for c in ('"', '\n', '\r', '[', ']')) for x in mesh_terms):
        raise ValueError('MeSH术语含查询控制符或为空。')
    if verified_names is not None and not identity_sources:
        raise ValueError('已核实名词必须登记来源；声明不等于程序完成药物身份核对。')
    terms = ['"' + n + '"[Title/Abstract]' for n in names] + ['"' + n + '"[MeSH Terms]' for n in mesh_terms]
    base = '(' + ' OR '.join(terms) + ')'
    registry = load(ROOT / 'config/source_registry.json')['sources']
    tasks = [{'source': s['id'], 'state': 'not_searched', 'entry': s['entry'],
              'query_terms': names, 'note': '候选任务；需核实身份并实际执行，不是检索结果。'} for s in registry]
    queries = {k: f'{base} AND ({v})' for k, v in TOPICS.items()}
    return {'drug_input': drug, 'created_at': datetime.now(timezone.utc).isoformat(),
            'identity_status': 'caller_confirmed_terms' if verified_names is not None else 'unconfirmed',
            'aliases_require_source_confirmation': [] if verified_names is not None else names,
            'verified_names_declared': names if verified_names is not None else [],
            'mesh_terms_declared': mesh_terms, 'identity_sources': identity_sources or [],
            'pubmed_base_query': base,
            'tasks': tasks, 'pubmed_queries': queries,
            'pubmed_search_links': {k: 'https://pubmed.ncbi.nlm.nih.gov/?' + urlencode({'term': v}) for k, v in queries.items()},
            'limits': '未执行搜索；名词核实由调用者登记，不证明文献直接研究目标盐型、制剂或规格；产品身份与内容适用性仍须复核。'}

def condition_text(conditions: object) -> str:
    """Display every declared condition without supplying missing clinical facts."""
    if not isinstance(conditions, dict) or not conditions:
        return ''
    labels = {'study_id': '研究ID', 'formulation': '制剂', 'specification': '规格',
              'dose': '剂量', 'food': '餐态', 'population': '人群', 'n': '例数',
              'analysis_set': '分析集', 'design': '设计', 'regimen': '给药状态',
              'analyte': '检测物', 'matrix': '样本基质', 'parameter': '参数',
              'unit': '单位', 'statistic': '统计量', 'dispersion': '离散度',
              'last_sampling_time': '采血末点', 'limitations': '局限'}
    parts = []
    for key, value in conditions.items():
        displayed = (json.dumps(value, ensure_ascii=False, sort_keys=True)
                     if isinstance(value, (dict, list)) or value is None or isinstance(value, bool)
                     else str(value))
        parts.append(labels.get(key, str(key)) + '：' + displayed)
    return '【研究/适用条件（按输入保留）】' + '；'.join(parts)

def validate(data: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    for field in ('title', 'drug', 'as_of', 'kind', 'identity', 'coverage', 'sources', 'claims', 'sections'):
        if field not in data: errors.append('缺少字段:' + field)
    if errors: return errors, warnings
    for field in ('identity', 'coverage'):
        if not isinstance(data[field], dict): errors.append(field + '必须为对象')
    for field in ('sources', 'claims', 'sections'):
        if not isinstance(data[field], list) or any(not isinstance(x, dict) for x in data[field]): errors.append(field + '必须为对象数组')
    if errors: return errors, warnings
    if 'drug' in data['identity'] and data['identity']['drug'] != data['drug']:
        errors.append('identity.drug与顶层drug冲突；别名/INN/盐型不自动合并')
    try: date.fromisoformat(data['as_of'])
    except (ValueError, TypeError): errors.append('as_of必须为YYYY-MM-DD')
    if data['kind'] not in ('template', 'draft'): errors.append('仅允许template/draft，不由程序生成批准状态')
    for key in REQUIRED:
        item = data['coverage'].get(key, {})
        state = item.get('state')
        if state not in STATES: errors.append('来源状态缺失/无效:' + key)
        elif state != 'not_searched' and (not item.get('query') or not item.get('checked_at')):
            errors.append('实际搜索状态需原检索式和时间:' + key)
        if state in ('not_searched', 'partial', 'access_failed'):
            warnings.append(key + ':' + str(state))
    sources = {}
    for s in data['sources']:
        sid = s.get('id')
        if not sid or sid in sources: errors.append('source_id缺失或重复:' + str(sid))
        sources[sid] = s
        if not s.get('title') or not safe_http(s.get('url', '')): errors.append('来源题名或URL无效:' + str(sid))
        if not s.get('accessed_at'): errors.append('来源缺访问日期:' + str(sid))
        if s.get('access_level') not in ('fulltext', 'abstract', 'metadata', 'webpage'):
            errors.append('来源获取层级无效:' + str(sid))
    claims = {}
    for c in data['claims']:
        cid = c.get('id')
        if not cid or cid in claims: errors.append('claim_id缺失或重复:' + str(cid))
        claims[cid] = c
        if not c.get('text'): errors.append('主张缺正文:' + str(cid))
        state = c.get('status')
        if state not in ('source_supported', 'inference', 'evidence_gap', 'author_note'): errors.append('主张状态无效:' + str(cid))
        if state == 'author_note' and data['kind'] != 'template': errors.append('author_note仅限非临床模板说明:' + str(cid))
        refs = c.get('source_ids', [])
        if state in ('source_supported', 'inference') and not refs: errors.append('主张缺来源:' + str(cid))
        if state in ('source_supported', 'inference') and c.get('support_review') != 'content_checked':
            errors.append('支持性未核对；quote_match不可替代:' + str(cid))
        if state == 'source_supported' and c.get('applicability') != 'direct':
            errors.append('间接/未知适用性不能作为目标的直接事实:' + str(cid))
        for sid in refs:
            if sid not in sources: errors.append('未知来源:' + str(cid) + '/' + str(sid))
            if not c.get('locators', {}).get(sid): errors.append('缺原文定位:' + str(cid) + '/' + str(sid))
            if c.get('critical') and state == 'source_supported' and sources.get(sid, {}).get('access_level') in ('abstract', 'metadata'):
                errors.append('关键直接主张不能仅有摘要/元数据:' + str(cid))
            if c.get('critical') and state == 'source_supported' and any(
                value in ('metadata_only', 'abstract_only', 'extracted_text_snippet')
                for value in (sources.get(sid, {}).get('document_state'), c.get('document_state'))
            ):
                errors.append('关键直接主张不能仅有摘要/元数据/片段:' + str(cid))
        if 'conditions' in c and not isinstance(c['conditions'], dict):
            errors.append('研究/适用条件必须为对象:' + str(cid))
        if c.get('critical') and not c.get('conditions'): errors.append('关键主张缺研究/适用条件:' + str(cid))
    used = set()
    for sec in data['sections']:
        if not sec.get('title'): errors.append('章节缺标题')
        ids = list(sec.get('claim_ids', []))
        for table in sec.get('tables', []):
            headers = table.get('headers', [])
            if not headers: errors.append('表格缺表头')
            for row in table.get('rows', []):
                if len(row) != len(headers): errors.append('表格列数不一致')
                for cell in row:
                    if not isinstance(cell, dict) or len(set(cell) & {'label', 'claim_id'}) != 1:
                        errors.append('表格单元格必须是label或claim_id'); continue
                    if 'claim_id' in cell: ids.append(cell['claim_id'])
                    elif re.search(r'\d', str(cell['label'])) and data['kind'] != 'template':
                        errors.append('含数值单元格必须绑定claim而非label')
        for cid in ids:
            if cid not in claims: errors.append('章节/表格引用未知claim:' + str(cid))
            else: used.add(cid)
    if set(claims) - used: warnings.append('存在未在报告展示的claim:' + ','.join(sorted(set(claims) - used)))
    warnings.append('仅结构校验；未验证医学真实性、链接落地内容、查全率或独立人批准。')
    return errors, warnings

def xml_text(node: ET.Element | None) -> str:
    return ''.join(node.itertext()).strip() if node is not None else ''

def parse_pubmed(raw: bytes) -> list[dict]:
    root = ET.fromstring(raw)
    if root.tag != 'PubmedArticleSet' or root.find('.//ERROR') is not None:
        raise ValueError('EFetch不是有效PubmedArticleSet或含ERROR；不能作为零记录。')
    result = []
    for item in root:
        if item.tag not in ('PubmedArticle', 'PubmedBookArticle'):
            raise ValueError('EFetch含未支持记录类型:' + item.tag)
        book = item.tag == 'PubmedBookArticle'
        cit = item.find('BookDocument' if book else 'MedlineCitation')
        article = cit if book else item.find('MedlineCitation/Article')
        if cit is None or article is None:
            raise ValueError('EFetch记录缺BookDocument/MedlineCitation/Article。')
        pmid = cit.findtext('PMID', '')
        abstracts = article.findall('Abstract/AbstractText')
        article_ids = item.findall(('PubmedBookData' if book else 'PubmedData') + '/ArticleIdList/ArticleId')
        doi = next((xml_text(x) for x in article_ids if x.get('IdType') == 'doi'), '')
        pmc = next((xml_text(x) for x in article_ids if x.get('IdType') == 'pmc'), '')
        flags = [x.get('RefType', '') for x in cit.findall('CommentsCorrectionsList/CommentsCorrections')]
        types = [xml_text(x) for x in article.findall('PublicationTypeList/PublicationType')]
        authors = [((x.findtext('LastName', '') + ' ' + (x.findtext('ForeName') or x.findtext('Initials', ''))).strip() or x.findtext('CollectiveName', '')) for x in article.findall('AuthorList/Author')]
        sections = [{'label': x.get('Label') or x.get('NlmCategory') or '', 'text': xml_text(x)} for x in abstracts]
        other_abstracts = []
        for other in cit.findall('OtherAbstract'):
            other_sections = [{'label': x.get('Label') or x.get('NlmCategory') or '', 'text': xml_text(x)} for x in other.findall('AbstractText')]
            other_abstracts.append({'language': other.get('Language', ''), 'type': other.get('Type', ''),
                                    'sections': other_sections,
                                    'text': '\n\n'.join((x['label'] + ': ' if x['label'] else '') + x['text'] for x in other_sections),
                                    'copyright': other.findtext('CopyrightInformation', '')})
        has_abstract = bool(abstracts) or any(x['sections'] for x in other_abstracts)
        year = article.findtext('Book/PubDate/Year' if book else 'Journal/JournalIssue/PubDate/Year', '')
        if not year: year = article.findtext('PubDate/Year', '')
        result.append({'pmid': pmid, 'doi': doi, 'title': xml_text(article.find('ArticleTitle')),
          'record_type': item.tag, 'pmid_version': cit.find('PMID').get('Version', '') if cit.find('PMID') is not None else '',
          'authors': authors, 'journal': xml_text(article.find('Book/BookTitle' if book else 'Journal/Title')),
          'year': year, 'medline_date': article.findtext('Journal/JournalIssue/PubDate/MedlineDate', ''),
          'abstract': '\n\n'.join((x['label'] + ': ' if x['label'] else '') + x['text'] for x in sections),
          'abstract_sections': sections, 'languages': [xml_text(x) for x in article.findall('Language')],
          'other_abstracts': other_abstracts, 'abstract_copyright': article.findtext('Abstract/CopyrightInformation', ''),
          'vernacular_title': article.findtext('VernacularTitle', ''),
          'publication_types': types, 'correction_flags': flags,
          'correction_relationships': [{'type': x.get('RefType', ''), 'pmid': x.findtext('PMID', ''),
                                       'note': x.findtext('Note', ''), 'reference': x.findtext('RefSource', '')}
                                      for x in cit.findall('CommentsCorrectionsList/CommentsCorrections')],
          'history_dates': [{'status': x.get('PubStatus', ''), 'year': x.findtext('Year', ''),
                            'month': x.findtext('Month', ''), 'day': x.findtext('Day', '')}
                           for x in item.findall(('PubmedBookData' if book else 'PubmedData') + '/History/PubMedPubDate')],
          'mesh_headings': [{'descriptor': xml_text(x.find('DescriptorName')), 'qualifiers': [xml_text(q) for q in x.findall('QualifierName')]}
                           for x in cit.findall('MeshHeadingList/MeshHeading')],
          'pmc_id': pmc, 'fulltext_links': ['https://pmc.ncbi.nlm.nih.gov/articles/' + pmc + '/'] if pmc else [],
          'fulltext_retrieved': False, 'document_state': 'abstract_only' if has_abstract else 'metadata_only',
          'retraction_or_correction_review_required': bool(flags) or any('Retract' in t or 'Erratum' in t for t in types),
          'access_level': 'abstract' if has_abstract else 'metadata',
          'url': 'https://pubmed.ncbi.nlm.nih.gov/' + pmid + '/',
          'classification_status': 'pending_content_review', 'scientific_support': 'not_evaluated',
          'target_salt_formulation_applicability': 'not_evaluated', 'human_approval': False})
    return result

_NCBI_THREAD_LOCK = threading.Lock()

def rate_limit_ncbi(interval: float = 0.5) -> None:
    """At most two admissions/sec across local processes, including legacy adapter.

    One OS lock and monotonic timestamp in the task host temporary directory. This
    does not coordinate other machines sharing the same public IP.
    """
    if interval < 0.5: raise ValueError('NCBI间隔不能低于0.5秒。')
    path = Path(tempfile.gettempdir()) / 'matrix-ncbi-rate-limit-v1.lock'
    with _NCBI_THREAD_LOCK, path.open('a+b') as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0: handle.write(b'0'); handle.flush()
        started = time.monotonic()
        while True:
            try:
                handle.seek(0)
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except (OSError, BlockingIOError):
                if time.monotonic() - started > 40: raise RuntimeError('NCBI共享限速锁超时。') from None
                time.sleep(0.02)
        try:
            handle.seek(0)
            try: last = float(handle.read().decode('ascii'))
            except (ValueError, UnicodeError): last = 0.0
            now = time.monotonic()
            # A future monotonic value can occur after a reboot; discard it safely.
            wait = interval - (now - last) if 0 <= last <= now else 0
            if wait > 0: time.sleep(wait)
            handle.seek(0); handle.truncate()
            handle.write(str(time.monotonic()).encode('ascii')); handle.flush()
        finally:
            handle.seek(0)
            if os.name == 'nt': msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else: fcntl.flock(handle, fcntl.LOCK_UN)

class EUtils:
    """Shared host rate limiting. Never log keys, email or authenticated URLs."""
    def __init__(self, include_credentials: bool = True) -> None:
        self.include_credentials = include_credentials
    def get(self, endpoint: str, params: dict) -> bytes:
        if endpoint not in ('esearch.fcgi', 'efetch.fcgi'):
            raise ValueError('未允许的EUtils endpoint。')
        params = dict(params, tool='drug_research_report')
        if self.include_credentials and os.getenv('NCBI_API_KEY'): params['api_key'] = os.environ['NCBI_API_KEY']
        if self.include_credentials and os.getenv('NCBI_EMAIL'): params['email'] = os.environ['NCBI_EMAIL']
        url = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/' + endpoint + '?' + urlencode(params)
        for attempt in range(4):
            rate_limit_ncbi()
            try:
                with urlopen(Request(url, headers={'User-Agent': 'drug-research-report/0.1'}), timeout=40) as r:
                    return r.read()
            except HTTPError as exc:
                if exc.code not in (429, 500, 502, 503, 504) or attempt == 3:
                    raise RuntimeError(f'E-utilities HTTP {exc.code}; 请求失败，非无文献。') from None
                retry = exc.headers.get('Retry-After', '')
                time.sleep(min(10.0, float(retry)) if retry.isdigit() else 2 ** attempt)
            except (URLError, TimeoutError):
                if attempt == 3: raise RuntimeError('E-utilities网络超时/失败，非无文献。') from None
                time.sleep(2 ** attempt)
        raise RuntimeError('E-utilities未完成')

def collect_pubmed(query: str, out: Path, limit: int, client: EUtils | None = None) -> dict:
    if not 1 <= limit <= 9999: raise ValueError('limit须为1..9999；更大任务按可复现分段检索。')
    out.mkdir(parents=True, exist_ok=False)  # preserve earlier runs, never overwrite evidence
    log = {'query': query, 'checked_at': datetime.now(timezone.utc).isoformat(), 'limit': limit,
           'state': 'access_failed', 'total_hits': None, 'retrieved': 0, 'truncated': None}
    client = client or EUtils()
    try:
        raw = client.get('esearch.fcgi', {'db': 'pubmed', 'term': query, 'retmode': 'json', 'retmax': limit})
        (out / 'esearch.json').write_bytes(raw)
        search = json.loads(raw)['esearchresult']
        if search.get('error') or search.get('ERROR'): raise ValueError('ESearch返回错误')
        ids = list(dict.fromkeys(search.get('idlist', [])))
        log.update(total_hits=int(search['count']), query_translation=search.get('querytranslation'), warnings=search.get('warninglist', {}))
        records = []
        for index in range(0, len(ids), 100):
            block = client.get('efetch.fcgi', {'db': 'pubmed', 'id': ','.join(ids[index:index+100]), 'retmode': 'xml'})
            (out / f'pubmed_{index//100+1:03}.xml').write_bytes(block)
            records.extend(parse_pubmed(block))
        by_id = {r['pmid']: r for r in records}
        records = list(by_id.values())
        log.update(retrieved=len(records), selected_ids=len(ids), missing_selected_ids=sorted(set(ids)-set(by_id)),
                   unexpected_ids=sorted(set(by_id)-set(ids)), truncated=len(records) < log['total_hits'])
        log['state'] = 'partial' if log['truncated'] or log['unexpected_ids'] else ('searched_hits' if records else 'searched_no_hits')
        save(out / 'literature.json', records)
        fields = ['pmid', 'doi', 'title', 'authors', 'journal', 'year', 'access_level', 'url', 'classification_status']
        with (out / 'literature.csv').open('w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader()
            for r in records:
                row = {k: ('; '.join(r[k]) if isinstance(r[k], list) else r[k]) for k in fields}
                writer.writerow({k: "'" + str(v) if str(v).startswith(('=', '+', '-', '@')) else v for k,v in row.items()})
        ris = []
        clean = lambda x: re.sub(r'[\r\n]+', ' ', str(x))
        for r in records:
            ris += ['TY  - JOUR', 'ID  - ' + r['pmid'], 'TI  - ' + clean(r['title'])]
            ris += ['AU  - ' + clean(a) for a in r['authors']]
            ris += ['JO  - ' + clean(r['journal']), 'PY  - ' + r['year'], 'DO  - ' + r['doi'], 'UR  - ' + r['url'], 'ER  - ', '']
        (out / 'literature.ris').write_text('\n'.join(ris), encoding='utf-8')
        return log
    finally:
        save(out / 'search_log.json', log)

def reference_attribution(source: dict) -> str:
    """Display only supplied author/institution metadata, without inventing it."""
    authors = source.get('authors')
    if isinstance(authors, list) and authors and all(isinstance(x, str) and x.strip() for x in authors):
        text = ', '.join(authors[:3]) + (' et al.' if len(authors) > 3 else '')
    else:
        publisher = source.get('publisher')
        text = publisher.strip() if isinstance(publisher, str) else ''
    return ('作者/机构：' + text + '。') if text else ''


def render_markdown(data: dict) -> str:
    """The same mechanical claim mapping used by render; no model or synthesis."""
    errors, _ = validate(data)
    if errors: raise ValueError('\n'.join(errors))
    sources = {s['id']: s for s in data['sources']}
    claims = {c['id']: c for c in data['claims']}
    order = []
    for section in data['sections']:
        ids = list(section.get('claim_ids', []))
        for table in section.get('tables', []):
            ids.extend(cell['claim_id'] for row in table.get('rows', []) for cell in row if 'claim_id' in cell)
        for cid in ids:
            for sid in claims[cid].get('source_ids', []):
                if sid not in order: order.append(sid)
    lines = ['# '+data['title'], '', '资料截止：'+data['as_of']+'；状态：'+data['kind'], '']
    def md_claim(cid):
        c=claims[cid]; prefix={'inference':'【条件性推断】','evidence_gap':'【证据缺口】'}.get(c['status'],'')
        refs=''.join(f'[{order.index(s)+1}](#ref-{order.index(s)+1})' for s in c.get('source_ids',[]))
        conditions=condition_text(c.get('conditions'))
        return prefix+c['text']+('\n\n'+conditions if conditions else '')+refs
    for i,s in enumerate(data['sections'],1):
        lines += [f'## {i} {s["title"]}', '']+[md_claim(cid) for cid in s.get('claim_ids',[])] + ['']
        for tb in s.get('tables',[]):
            esc=lambda x:x.replace('|','\\|').replace('\n','<br>')
            lines += [tb.get('caption',''), '| '+' | '.join(map(esc,tb['headers']))+' |','|'+'---|'*len(tb['headers'])]
            for row in tb.get('rows',[]):
                lines.append('| '+' | '.join(esc(md_claim(c['claim_id']) if 'claim_id' in c else c['label']) for c in row)+' |')
    lines += ['## 参考文献','']
    for n,sid in enumerate(order,1):
        s=sources[sid]
        loc = list(dict.fromkeys(c.get('locators', {}).get(sid, '') for c in data['claims'] if sid in c.get('source_ids', [])))
        lines.append(f'<a id="ref-{n}"></a>[{n}] ' + reference_attribution(s) + f'[{s["title"]}]({s["url"]})，版本/日期：{s.get("version", "未标明")}；访问：{s["accessed_at"]}。'
                     + ('定位：'+'；'.join(x for x in loc if x)+'。' if any(loc) else ''))
    return '\n\n'.join(lines)


def render(data: dict, output: Path) -> dict:
    output = Path(output)
    if output.suffix.lower() != '.docx': raise ValueError('render输出必须使用.docx扩展名')
    companion = output.with_suffix('.md')
    if any(p.exists() or p.is_symlink() for p in (output, companion)):
        raise ValueError('输出已存在；请使用新版本文件名，避免覆盖。')
    errors, warnings = validate(data)
    if errors: raise ValueError('\n'.join(errors))
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    style = load(ROOT / 'config/report_style.json')
    d = Document(); sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Cm(style['margin_cm'])
    for name in ('Normal', 'Title', 'Heading 1', 'Heading 2'):
        s = d.styles[name]; s.font.name = style['latin_font']
        rf = s._element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ('asciiTheme', 'hAnsiTheme', 'eastAsiaTheme', 'cstheme', 'csTheme'):
            rf.attrib.pop(qn('w:' + attr), None)
        rf.set(qn('w:eastAsia'), style['east_asia_font'])
        lang = OxmlElement('w:lang'); lang.set(qn('w:eastAsia'), 'zh-CN')
        s._element.get_or_add_rPr().append(lang)
        s.font.color.rgb = RGBColor(0, 0, 0)
    normal = d.styles['Normal']; normal.font.size = Pt(style['body_pt'])
    normal.paragraph_format.line_spacing = style['line_spacing']
    normal.paragraph_format.space_after = Pt(6)
    d.styles['Title'].font.size = Pt(23); d.styles['Title'].font.bold = True
    # Some installed python-docx templates carry an inherited decorative title rule.
    title_ppr = d.styles['Title']._element.find(qn('w:pPr'))
    if title_ppr is not None:
        for border in list(title_ppr.findall(qn('w:pBdr'))): title_ppr.remove(border)
    d.styles['Title'].font.underline = False
    d.styles['Heading 1'].font.size = Pt(15); d.styles['Heading 1'].font.bold = True
    d.styles['Heading 2'].font.size = Pt(12); d.styles['Heading 2'].font.bold = True
    d.settings.element.append(OxmlElement('w:updateFields'))
    d.settings.element[-1].set(qn('w:val'), 'true')
    bookmark_id = 0
    def font(run, blue=False):
        run.font.name = style['latin_font']
        run._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), style['east_asia_font'])
        if blue: run.font.color.rgb = RGBColor.from_string(style['link_color'])
    def inline(p, text):
        flags = set()
        for token in re.split(r'(</?(?:i|sub|sup)>)', text):
            if re.fullmatch(r'<(i|sub|sup)>', token): flags.add(token[1:-1]); continue
            if re.fullmatch(r'</(i|sub|sup)>', token): flags.discard(token[2:-1]); continue
            if not token: continue
            r = p.add_run(token); font(r)
            r.italic = 'i' in flags; r.font.subscript = 'sub' in flags; r.font.superscript = 'sup' in flags
    def bookmark(p, name):
        nonlocal bookmark_id
        bookmark_id += 1
        a = OxmlElement('w:bookmarkStart'); a.set(qn('w:id'), str(bookmark_id)); a.set(qn('w:name'), name)
        b = OxmlElement('w:bookmarkEnd'); b.set(qn('w:id'), str(bookmark_id))
        p._p.insert(0, a); p._p.append(b)
    def link(p, text, url=None, anchor=None, underline=False):
        h = OxmlElement('w:hyperlink')
        if url: h.set(qn('r:id'), p.part.relate_to(url, RT.HYPERLINK, is_external=True))
        if anchor: h.set(qn('w:anchor'), anchor)
        r = OxmlElement('w:r'); prop = OxmlElement('w:rPr')
        f = OxmlElement('w:rFonts'); f.set(qn('w:ascii'), style['latin_font']); f.set(qn('w:hAnsi'), style['latin_font']); f.set(qn('w:eastAsia'), style['east_asia_font']); prop.append(f)
        c = OxmlElement('w:color'); c.set(qn('w:val'), style['link_color']); prop.append(c)
        u = OxmlElement('w:u'); u.set(qn('w:val'), 'single' if underline else 'none'); prop.append(u)
        r.append(prop); t = OxmlElement('w:t'); t.text = text; r.append(t); h.append(r); p._p.append(h)
    def field(p, instruction, cached='待更新'):
        # Preserve the user's blue field result when Word replaces its cached page number.
        # Native Word rejects the reversed switch order in a simple PAGEREF field.
        formatted = (instruction[:-3] + ' \\* MERGEFORMAT \\h' if instruction.endswith(' \\h')
                     else instruction + ' \\* MERGEFORMAT')
        el = OxmlElement('w:fldSimple'); el.set(qn('w:instr'), formatted)
        r = OxmlElement('w:r'); prop = OxmlElement('w:rPr'); c = OxmlElement('w:color'); c.set(qn('w:val'), style['link_color']); prop.append(c)
        f = OxmlElement('w:rFonts'); f.set(qn('w:ascii'), style['latin_font']); f.set(qn('w:hAnsi'), style['latin_font']); f.set(qn('w:eastAsia'), style['east_asia_font']); prop.append(f)
        r.append(prop); t = OxmlElement('w:t'); t.text = str(cached); r.append(t); el.append(r); p._p.append(el)
    h = sec.header.paragraphs[0]; r = h.add_run('药品调研 | ' + data['drug']); font(r, True); r.font.size = Pt(9)
    f = sec.footer.paragraphs[0]; f.alignment = 2
    r = f.add_run('第 '); font(r, True); field(f, 'PAGE'); r = f.add_run(' 页'); font(r, True)
    d.core_properties.title = data['title']; d.core_properties.author = ''; d.core_properties.comments = ''
    d.add_paragraph(data['title'], 'Title')
    d.add_paragraph('资料截止：' + data['as_of'] + '    版本：0.1.0    状态：' + ('结构与样式示例' if data['kind']=='template' else '调研草稿，待独立复核'))
    d.add_paragraph('范围：' + data['identity'].get('scope', '以报告具体范围为准；不替代方案批准。'))
    d.add_heading('目录', 1)
    for i, s in enumerate(data['sections'], 1):
        p = d.add_paragraph(); link(p, f'{i}  {s["title"]}', anchor='SEC_' + str(i))
        p.add_run('  '); field(p, 'PAGEREF SEC_' + str(i) + ' \\h')
    p = d.add_paragraph(); link(p, '参考文献', anchor='BIB'); p.add_run('  '); field(p, 'PAGEREF BIB \\h')
    d.add_page_break()
    sources = {s['id']: s for s in data['sources']}; claims = {c['id']: c for c in data['claims']}
    order = []
    def show_claim(p, cid):
        c = claims[cid]
        prefix = {'inference':'【条件性推断】', 'evidence_gap':'【证据缺口】'}.get(c['status'], '')
        inline(p, prefix + c['text'])
        conditions = condition_text(c.get('conditions'))
        if conditions: inline(p, '\n' + conditions)
        for sid in c.get('source_ids', []):
            if sid not in order: order.append(sid)
            n = order.index(sid) + 1; link(p, f'[{n}]', anchor='REF_' + str(n))
    for i, s in enumerate(data['sections'], 1):
        if s.get('page_break_before') and i > 1: d.add_page_break()
        p = d.add_heading(f'{i}  {s["title"]}', 1); bookmark(p, 'SEC_' + str(i))
        for cid in s.get('claim_ids', []): show_claim(d.add_paragraph(), cid)
        for tb in s.get('tables', []):
            d.add_paragraph(tb.get('caption', ''))
            t = d.add_table(rows=1, cols=len(tb['headers'])); t.style = 'Table Grid'
            for j, label in enumerate(tb['headers']):
                inline(t.rows[0].cells[j].paragraphs[0], label)
                for r in t.rows[0].cells[j].paragraphs[0].runs: r.bold=True
            pr = t.rows[0]._tr.get_or_add_trPr(); pr.append(OxmlElement('w:tblHeader'))
            for row in tb.get('rows', []):
                cells = t.add_row().cells
                for j, cell in enumerate(row):
                    if 'claim_id' in cell: show_claim(cells[j].paragraphs[0], cell['claim_id'])
                    else: inline(cells[j].paragraphs[0], cell['label'])
            for row in t.rows:
                row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
                for cell in row.cells:
                    for p in cell.paragraphs:
                        p.paragraph_format.space_after=Pt(3); p.paragraph_format.line_spacing=1.15
                        for r in p.runs: r.font.size=Pt(9.5)
    p = d.add_heading('参考文献', 1); bookmark(p, 'BIB')
    for n, sid in enumerate(order, 1):
        s = sources[sid]; p=d.add_paragraph(); bookmark(p, 'REF_'+str(n))
        r=p.add_run(f'[{n}] '); font(r, True)
        inline(p, reference_attribution(s))
        link(p, s['title'], url=s['url'], underline=True)
        inline(p, '。版本/日期：' + s.get('version','未标明') + '；访问：' + s['accessed_at'] + '。')
        loc = list(dict.fromkeys(c.get('locators', {}).get(sid, '') for c in data['claims'] if sid in c.get('source_ids', [])))
        if any(loc): inline(p, '定位：' + '；'.join(x for x in loc if x) + '。')
    # Companion and application Markdown use this same mapping, never a second synthesis.
    markdown = render_markdown(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    created = []
    try:
        # Reserve both paths exclusively before writing either; a racing writer wins safely.
        with ExitStack() as stack:
            docx_file = stack.enter_context(output.open('xb')); created.append(output)
            md_file = stack.enter_context(companion.open('x', encoding='utf-8')); created.append(companion)
            d.save(docx_file)
            md_file.write(markdown)
    except Exception:
        for path in created: path.unlink(missing_ok=True)
        raise
    return {'warnings': warnings, 'cited_sources':len(order), 'docx':str(output), 'toc_status':'字段已建立，须在实际渲染后缓存/更新页码', 'medical_approval':False}

def cache_toc(path: Path, page_map: dict) -> None:
    """Cache only observed pagination, supplied by the operator after final rendering."""
    from lxml import etree
    ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
    with zipfile.ZipFile(path) as z: files={n:z.read(n) for n in z.namelist()}
    root=etree.fromstring(files['word/document.xml'])
    for f in root.findall('.//w:fldSimple', ns):
        instr=f.get('{'+ns['w']+'}instr','')
        if instr.startswith('PAGEREF '):
            target=instr.split()[1]
            if target not in page_map or not isinstance(page_map[target],int) or page_map[target]<1:
                raise ValueError('缺实际页码:'+target)
            t=f.find('.//w:t',ns); t.text=str(page_map[target])
    files['word/document.xml']=etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
    tmp=path.with_suffix('.tmp.docx')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
        for n,b in files.items():z.writestr(n,b)
    tmp.replace(path)

def main() -> int:
    p=argparse.ArgumentParser(description=__doc__); sp=p.add_subparsers(dest='command',required=True)
    a=sp.add_parser('plan');a.add_argument('--drug',required=True);a.add_argument('--alias',action='append',default=[]);a.add_argument('--out',required=True)
    a=sp.add_parser('pubmed');a.add_argument('--query',required=True);a.add_argument('--out',required=True);a.add_argument('--limit',type=int,default=200)
    a=sp.add_parser('validate');a.add_argument('input')
    a=sp.add_parser('render');a.add_argument('input');a.add_argument('--out',required=True)
    a=sp.add_parser('cache-toc');a.add_argument('docx');a.add_argument('--page-map',required=True)
    args=p.parse_args()
    try:
        if args.command=='plan':save(args.out,make_plan(args.drug,args.alias));print('候选检索计划已生成；尚未搜索。')
        elif args.command=='pubmed':print(json.dumps(collect_pubmed(args.query,Path(args.out),args.limit),ensure_ascii=False,indent=2))
        elif args.command=='validate':
            errors,warnings=validate(load(args.input));print(json.dumps({'errors':errors,'warnings':warnings,'medical_approval':False},ensure_ascii=False,indent=2));return 1 if errors else 0
        elif args.command=='render':print(json.dumps(render(load(args.input),Path(args.out)),ensure_ascii=False,indent=2))
        else:cache_toc(Path(args.docx),load(args.page_map));print('仅缓存所提供的实际页码；应重渲染确认分页不变。')
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RuntimeError, ET.ParseError) as exc:
        print('未完成：'+str(exc),file=sys.stderr);return 2
    return 0
if __name__=='__main__':raise SystemExit(main())
