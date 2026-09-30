"""Generate an isolated, prominently labelled SYNTHETIC review example.

Never call against reference_data. No network, real guidance or medical claims.
"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reference_library import incremental as inc
from reference_library import update_review as review


def record(fid, content, name, title):
    sha = inc.digest(content)
    return dict(file_id=fid, source_id=fid.rsplit('-F', 1)[0], title=title, source_title='合成演示来源，非真实机构',
        original_filename=name, original_relative_path='98_原文库/演示分类/'+name, asset_path='files/'+sha+'.txt',
        sha256=sha, bytes=len(content), format='html-text', file_version='合成演示版本', file_status=inc.PENDING,
        keywords=['合成演示'], topics=['演示主题'], topic_ids=['01'], language='中文', publishing_jurisdiction='演示地区',
        kind='合成数据', is_default=False, role='演示资料', acquisition_state='已取得文件，全文完整性未核验',
        source_url='https://example.org/synthetic', download_url='https://example.org/synthetic.txt',
        publisher='合成演示机构，非真实发布者', project_applicability_verified=False)


def generate(destination: Path) -> dict:
    destination = inc._no_links(destination)
    destination.mkdir(mode=0o700, exist_ok=False)
    base, inbox, candidate = [destination/x for x in ('synthetic-base','synthetic-inbox','synthetic-candidate')]
    (base/'files').mkdir(parents=True);inbox.mkdir()
    old_text = '合成演示旧文件；无医学或监管含义。'.encode()
    old = record('DEMO1-F001',old_text,'旧文件_演示.txt','【合成演示】旧版登记示例')
    old['file_version']='演示V1（不是实际版本）'
    catalog = dict(schema_version=1,catalog_version='SYNTHETIC-BASE',
        sources=[dict(id='DEMO1',title='合成演示来源',topics=['01'],status=inc.PENDING,url='https://example.org')],
        files=[old],topics=[dict(key='01',name='演示主题')],unclosed_items=[dict(id='DEMO-GAP',title='合成演示缺口',state='待核',closed=False,next_action='演示，不作真实任务')],
        retrieval_attempts=[dict(id='DEMO-FAIL',outcome='synthetic_download_failed')],chinese_audit=[])
    (base/'catalog.json').write_bytes(inc.encode(catalog));(base/old['asset_path']).write_bytes(old_text)
    entries=[]
    for fid,title,name in [('DEMO1-F002','【合成演示】新版候选登记','新版候选_演示.txt'),('DEMO2-F001','【合成演示】新增来源文件','新增来源_演示.txt')]:
        text=(title+'；无医学结论或监管含义。').encode();(inbox/name).write_bytes(text)
        r=record(fid,text,name,title)
        if fid=='DEMO1-F002':r['file_version']='演示V2（不是实际版本）'
        entries.append(dict(record=r,input_path=name,dates=dict(published_on=None,revised_on=None,effective_on=None,
                    retrieved_at='2026-10-01T00:00:00+00:00',basis={'retrieved_at':'合成演示固定时间；非真实获取日志'})))
    b=dict(schema_version=1,update_id='SYNTHETIC-DEMO-ONLY',base_catalog_sha256=inc.digest((base/'catalog.json').read_bytes()),
           catalog_version='SYNTHETIC-CANDIDATE',sources=[dict(id='DEMO2',title='【合成演示】新增来源',topics=['01'],url='https://example.org',status=inc.PENDING)],files=entries,
           version_links=[dict(old_file_id='DEMO1-F001',new_file_id='DEMO1-F002',kind='revision_candidate',basis='合成演示关系，未作真实正文比较')])
    bundle=inbox/'bundle.json';bundle.write_bytes(inc.encode(b))
    p=inc.prepare(base,bundle)[0];inc.stage(base,bundle,candidate,p['plan_sha256'])
    out=destination/'review'
    result=review.export_review(base,bundle,candidate,out)
    return {'demo_only':True,'review':str(out),'result':result}


if __name__ == '__main__':
    import json
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    print(json.dumps(generate(parser.parse_args().output),ensure_ascii=False,indent=2))
