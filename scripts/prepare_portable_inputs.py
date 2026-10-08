"""Verify and expand official archives and hash-locked Windows wheels locally.

Developer build helper only, no global installation or automatic download.
Fetch the declared public archives and pip-download the binary wheel lock first.
"""
from pathlib import Path,PurePosixPath
import argparse,email,hashlib,json,re,stat,zipfile


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def unpack(archive,target):
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            p=PurePosixPath(info.orig_filename)
            if p.is_absolute() or '..' in p.parts or '\\' in str(p) or ':' in str(p) or stat.S_ISLNK(info.external_attr>>16):
                raise ValueError('Unsafe archive member')
            if info.is_dir(): continue
            dest=target.joinpath(*p.parts);dest.parent.mkdir(parents=True,exist_ok=True)
            if dest.exists():raise ValueError('Archive member would overwrite existing file')
            dest.write_bytes(z.read(info))


def prepare(inputs,repo):
    inputs,repo=Path(inputs).resolve(),Path(repo).resolve()
    sources=json.loads((repo/'portable/runtime_sources.json').read_text(encoding='utf-8'))
    archive=inputs/'python-3.13.16-embed-amd64.zip'
    browser=inputs/'chrome-headless-shell-win64.zip'
    for component,path in ((sources['python'],archive),(sources['browser'],browser)):
        if sha(path)!=component['archive_sha256']:raise ValueError('Official input archive SHA mismatch')
    runtime=inputs/'runtime'
    if runtime.exists():raise ValueError('Use a fresh input directory; never update a used runtime')
    expected={line.split(' --hash=sha256:')[1].strip() for line in
              (repo/'portable/requirements.lock').read_text().splitlines() if line and not line.startswith('#')}
    wheels=list((inputs/'wheels').glob('*.whl'))
    if {sha(p) for p in wheels}!=expected:raise ValueError('Binary wheel lock coverage or hash mismatch')
    runtime.mkdir();unpack(archive,runtime)
    site=runtime/'site-packages';site.mkdir();deps=[]
    for wheel in sorted(wheels):
        unpack(wheel,site)
        with zipfile.ZipFile(wheel) as z:
            metadata=next(n for n in z.namelist() if n.endswith('.dist-info/METADATA'))
            m=email.message_from_bytes(z.read(metadata))
            licenses=[n for n in z.namelist() if not n.endswith('/') and
                      any(t in n.lower() for t in ('license','licence','copying','notice'))]
            if not licenses:raise ValueError('No retained dependency license: '+wheel.name)
            deps.append({'name':m['Name'],'version':m['Version'],'wheel':wheel.name,'wheel_sha256':sha(wheel),
                         'license':m.get('License-Expression') or m.get('License') or 'see included license files',
                         'license_files':['runtime/site-packages/'+n for n in licenses]})
    (runtime/'python313._pth').write_text('python313.zip\n.\nsite-packages\nimport site\n',encoding='utf-8')
    browsers=inputs/'browsers/chromium_headless_shell-1243';browsers.mkdir(parents=True,exist_ok=False)
    unpack(browser,browsers)
    py=deepcopy_json(sources['python']);py.update(url=py['source_url'],sha256_actual=sha(archive),size=archive.stat().st_size)
    br=deepcopy_json(sources['browser']);br['license_files']=['browsers/'+p.relative_to(inputs/'browsers').as_posix() for p in browsers.rglob('*')
              if p.is_file() and any(t in p.name.lower() for t in ('license','notice','copying','about'))]
    for name,value in (('dependencies.json',deps),('python_origin.json',py),('browser_origin.json',br)):
        (inputs/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return {'runtime':str(runtime),'dependencies':len(deps),'inputs_verified':True}


def deepcopy_json(value):return json.loads(json.dumps(value))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--inputs',required=True,type=Path)
    parser.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[1]);args=parser.parse_args()
    print(json.dumps(prepare(args.inputs,args.repo),ensure_ascii=False))
