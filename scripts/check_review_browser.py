"""Actual Chromium synthetic UI smoke. No source requests or user-device access."""
import argparse
import copy
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reference_library import update_review as rev
from reference_library import incremental as inc
from demo_update_review import generate
from playwright.sync_api import sync_playwright


def run(output: Path, executable: str | None = None):
    demo=generate(output);folder=Path(demo['review'])
    p=inc._json((folder/'review.json').read_bytes());l=inc._json((folder/'review-record.json').read_bytes())
    payload=(folder/'review.html').read_text(encoding='utf-8')
    with sync_playwright() as pw:
        kwargs={'headless':True}
        if executable:kwargs['executable_path']=executable
        browser=pw.chromium.launch(**kwargs)
        context=browser.new_context(accept_downloads=True,viewport={'width':1280,'height':900})
        page=context.new_page();errors=[];requests=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda r:requests.append(r.url))
        page.set_content(payload,wait_until='load')
        assert page.locator('article').count()==4
        assert page.locator('article input[type=checkbox]:visible').count()==0
        assert '新增文件 2' in page.locator('#counts').inner_text()
        page.click('#export');assert '填写意见人员' in page.locator('#message').inner_text()
        page.fill('#reviewer','SYNTHETIC browser tester')
        first=page.locator('article').first
        first.locator('select').nth(0).select_option('propose_include')
        first.locator('textarea').nth(0).fill('SYNTHETIC browser workflow only')
        page.click('#export');assert '必须提供原件' in page.locator('#message').inner_text()
        first.locator('select').nth(1).select_option('DEMO1-F002')
        first.locator('input:not([type=checkbox])').fill('合成演示正文块1')
        first.locator('textarea').nth(1).fill('SYNTHETIC evidence, not regulatory support')
        # Filter must not erase the first, now hidden opinion.
        page.select_option('#type','source');assert page.locator('article:visible').count()==1
        with page.expect_download() as event:page.click('#export')
        download=event.value;download.save_as(output/'browser-proposals.json')
        value=inc._json((output/'browser-proposals.json').read_bytes())
        assert len(value['items'])==1 and value['items'][0]['subject_id']=='file:DEMO1-F002'
        recorded=rev.append_proposals(p,value,l)
        assert len(rev.summarize(recorded,p)['unreviewed_subjects'])==3
        assert recorded['clinical_approval'] is False
        page.select_option('#type','');page.evaluate('window.scrollTo(0,0)');page.screenshot(path=str(output/'review-page.png'),full_page=False)
        # Source-supplied markup must stay inert, including a closing script tag.
        attack=copy.deepcopy(p);attack['subjects'][0]['title']='</script><script>window.PWNED=1</script>'
        page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
        page.set_content(rev.render_html(attack,rev.blank_ledger(attack)))
        assert page.evaluate('typeof window.PWNED')=='undefined'
        assert page.locator('article').first.locator('h2').inner_text()==attack['subjects'][0]['title']
        assert not errors, errors
        assert not requests, requests
        browser.close()
    result={'synthetic_browser_checks':'passed','subjects':4,'exported_proposals_validated':1,
            'external_requests':requests,'page_errors':errors,'human_usability_acceptance':False,'clinical_approval':False}
    (output/'browser-result.json').write_bytes(inc.encode(result))
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--executable')
    a=p.parse_args();run(a.output,a.executable)
