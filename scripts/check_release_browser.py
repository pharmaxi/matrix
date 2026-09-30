"""Synthetic package + real Chromium clicks, in-process HTTP interception only."""
import argparse
import json
import mimetypes
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.demo_update_review import generate
from reference_library import release_package as pack, incremental as inc
from reference_library.catalog import ReferenceLibrary


def run(destination: Path) -> dict:
    destination.mkdir(parents=True,exist_ok=False)
    demo=destination/'synthetic';generate(demo)
    args=(demo/'synthetic-base',demo/'synthetic-inbox/bundle.json',demo/'synthetic-candidate',demo/'review')
    plan=pack.prepare(*args);out=destination/'package';built=pack.build(*args,out,plan['plan_sha256'])
    from playwright.sync_api import sync_playwright, expect
    errors=[];external=[];requests=[]
    with sync_playwright() as p:
        executable=os.getenv('MATRIX_CHROMIUM_EXECUTABLE')
        browser=p.chromium.launch(headless=True,**({'executable_path':executable} if executable else {}))
        page=browser.new_page(viewport={'width':1360,'height':1100})
        page.on('pageerror',lambda err:errors.append(str(err)))
        def serve(route):
            u=urlsplit(route.request.url)
            if u.hostname!='matrix.test':external.append(route.request.url);route.abort();return
            target=(out/unquote(u.path).lstrip('/')).resolve()
            if not target.is_relative_to(out.resolve()) or not target.is_file():route.fulfill(status=404,body='not found');return
            requests.append(u.path)
            mime=mimetypes.guess_type(target.name)[0] or 'application/octet-stream'
            if mime.startswith('text/') or mime=='application/json':
                mime += '; charset=utf-8'  # Synthetic fixtures and generated pages are UTF-8.
            route.fulfill(status=200,body=target.read_bytes(),content_type=mime)
        page.route('**/*',serve)
        page.goto('http://matrix.test/OPEN_FIRST.html')
        assert page.get_by_role('heading',name='Matrix · 文献库待发布包').is_visible()
        assert '尚未授权发布' in page.locator('body').inner_text()
        page.screenshot(path=str(destination/'package-page.png'),full_page=True)
        page.get_by_role('link',name='按分类查资料',exact=True).click()
        page.get_by_role('link',name='01 演示主题',exact=True).click()
        page.get_by_role('link',name=re.compile('DEMO1-F002')).click()
        assert page.locator('#file-DEMO1-F002').count()==1
        original=ReferenceLibrary(out/'library').by_id['DEMO1-F002']
        expected_text=(out/'library'/original['asset_path']).read_text(encoding='utf-8')
        page.locator('a[href="../library/'+original['asset_path']+'"]').click()
        page.wait_for_url('http://matrix.test/library/'+original['asset_path'])
        expect(page.locator('body')).to_have_text(expected_text)
        assert '无医学结论或监管含义' in expected_text
        source_charset=page.evaluate('document.characterSet')
        assert source_charset.upper()=='UTF-8'
        page.goto('http://matrix.test/OPEN_FIRST.html')
        page.get_by_role('link',name='查看及填写复核意见').click()
        assert '建议纳入' in page.locator('body').inner_text()
        page.goto('http://matrix.test/LIMITS.html')
        assert '原有未关闭事项' in page.locator('body').inner_text()
        assert not errors and not external,(errors,external)
        browser.close()
    checked=pack.verify(out,built['manifest_sha256'])
    result={'synthetic_only':True,'page_errors':errors,'external_requests':external,
            'local_request_count':len(requests),'original_opened':True,'review_opened':True,
            'original_file_id':original['file_id'],'original_sha256':original['sha256'],
            'source_character_set':source_charset,
            'build':built,'verification':checked}
    (destination/'browser-result.json').write_bytes(inc.encode(result))
    # The digest is handed off outside the sealed package.
    (destination/'release-manifest.sha256').write_text(built['manifest_sha256']+'\n')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    print(json.dumps(run(p.parse_args().output),ensure_ascii=False,indent=2))
