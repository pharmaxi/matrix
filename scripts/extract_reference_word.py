"""One-off, non-OCR extraction; requires olefile and a caller-supplied LibreOffice.
Original bytes are never edited. Derived text is not a layout/semantic approval.
"""
import argparse
import hashlib
import json
import re
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
P0_IDS = ['CN001-F002', 'CN001-F003', 'CN035-F002', 'ICH046-F004',
          'ICH046-F005', 'ICH046-F006', 'CN016-F002']


def native_stream(path):
    import olefile
    with olefile.OleFileIO(path) as ole:
        word = ole.openstream('WordDocument').read()
        flags = struct.unpack_from('<H', word, 10)[0]
        if flags & 0x100:
            raise ValueError('Encrypted DOC unsupported')
        table = ole.openstream('1Table' if flags & 512 else '0Table').read()
        fc, length = struct.unpack_from('<II', word, 0x1a2)
        clx = table[fc:fc + length]
        i = 0
        while clx[i] == 1:
            i += 3 + struct.unpack_from('<H', clx, i + 1)[0]
        if clx[i] != 2:
            raise ValueError('Unsupported DOC piece table')
        size = struct.unpack_from('<I', clx, i + 1)[0]
        plc = clx[i + 5:i + 5 + size]
        if (size - 4) % 12:
            raise ValueError('Invalid piece table size')
        n = (size - 4) // 12
        cp = struct.unpack_from('<' + 'I' * (n + 1), plc)
        parts = []
        for j in range(n):
            value = struct.unpack_from('<I', plc, 4 * (n + 1) + 8 * j + 2)[0]
            compressed = bool(value & 0x40000000)
            pos = value & 0x3fffffff
            chars = cp[j + 1] - cp[j]
            raw = word[pos // 2:pos // 2 + chars] if compressed else word[pos:pos + chars * 2]
            # Compressed non-ASCII code pages need separate validation, never guess.
            if compressed and any(b > 127 for b in raw):
                raise ValueError('Non-ASCII compressed piece requires code-page validation')
            parts.append(raw.decode('ascii' if compressed else 'utf-16le'))
        return ''.join(parts)


def paragraph(element):
    return ''.join(e.text or '' if e.tag == W + 't' else '\t' if e.tag == W + 'tab'
                   else '\n' if e.tag in (W + 'br', W + 'cr') else '' for e in element.iter())


def extract(path, converted, row):
    raw = native_stream(path)
    units = []
    with zipfile.ZipFile(converted) as archive:
        root = ET.fromstring(archive.read('word/document.xml'))
        body = root.find(W + 'body')
        table_count = 0
        for position, element in enumerate(body, 1):
            if element.tag == W + 'p':
                text = paragraph(element)
                location = f'Word正文块{position}（段落；无固定物理页码）'
            elif element.tag == W + 'tbl':
                table_count += 1
                lines = []
                for ri, tr in enumerate(element.findall(W + 'tr'), 1):
                    for ci, tc in enumerate(tr.findall(W + 'tc'), 1):
                        value = '\n'.join(paragraph(p) for p in tc.findall('.//' + W + 'p'))
                        lines.append(f'表{table_count}/行{ri}/单元格{ci}: {value}')
                text = '\n'.join(lines)
                location = f'Word正文块{position}/表{table_count}（单元格顺序；合并布局见原件）'
            else:
                continue
            if text.strip():
                units.append({'location': location, 'text': text})
        body_text = ''.join(e.text or '' for e in root.iter(W + 't'))
        cjk = lambda text: ''.join(re.findall('[\u4e00-\u9fff]', text))
        if cjk(raw) != cjk(body_text):
            raise ValueError('Native/converted CJK sequence mismatch')
        extras = []
        for name in archive.namelist():
            if re.fullmatch(r'word/(header\d+|footer\d+|footnotes|endnotes)\.xml', name):
                extra = ET.fromstring(archive.read(name))
                text = '\n'.join(paragraph(p) for p in extra.iter(W + 'p'))
                if text.strip():
                    extras.append(name)
                    units.append({'location': f'Word部件 {name}（无固定物理页码）', 'text': text})
        images = len([n for n in archive.namelist() if n.startswith('word/media/')])
    return {'schema_version': 1, 'file_id': row['file_id'], 'source_sha256': row['sha256'],
            'method': 'libreoffice-docx-xml; native-DOC-piece-table-CJK-crosscheck',
            'status': 'text_partial_image_formula_unextracted' if row['file_id'] == 'ICH046-F005' else 'text_extracted_layout_unverified', 'ocr_used': False,
            'project_applicability_verified': False,
            'checks': {'native_cjk_sequence_equal': True, 'cjk_characters': len(cjk(raw)),
                       'tables': table_count, 'extra_text_parts': extras, 'embedded_media': images},
            'limitations': (['ICH046-F005含1张公式图片及ICH标识；公式图内文字未提取，保留缺口'] if row['file_id'] == 'ICH046-F005' else []) + ['无固定Word物理页码；保留正文块及表格单元格定位',
                           '中文字符顺序对照不等于全部符号、自动编号、图像和版式无损验收',
                           '原始字符流包含域代码和控制字符，不直接作为正文检索或科学证据'],
            'native_character_stream': raw, 'units': units}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, default=Path('reference_data'))
    p.add_argument('--libreoffice', required=True)
    args = p.parse_args()
    catalog = json.loads((args.root / 'catalog.json').read_text('utf-8'))
    rows = {r['file_id']: r for r in catalog['files']}
    target = args.root / 'extracted'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        for file_id in P0_IDS:
            row = rows[file_id]
            source = (args.root / row['asset_path']).resolve()
            payload = source.read_bytes()
            assert hashlib.sha256(payload).hexdigest() == row['sha256'] and len(payload) == row['bytes']
            subprocess.run([args.libreoffice, '--headless', f'-env:UserInstallation=file://{work}/profile',
                            '--convert-to', 'docx', '--outdir', work, str(source)], check=True,
                           capture_output=True, timeout=90)
            result = extract(source, Path(work) / (source.stem + '.docx'), row)
            (target / (file_id + '.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', 'utf-8')
            print(file_id, len(result['units']), result['checks'])


if __name__ == '__main__':
    main()
