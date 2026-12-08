"""Build an explicit clean Windows distribution from verified local inputs.

No installation, network access, source-data reads or in-place release updates.
The supplied runtime/browser are prepared separately from official archives.
"""
from pathlib import Path
from copy import deepcopy
import argparse, hashlib, json, shutil, subprocess, zipfile

ROOT_MODULES = '''alerting auth browser_pool browser_runtime cache_manager circuit_breaker config
data_integrity data_persistence data_quality_validator db drug_form_spec drug_identity drug_map
evidence_report_bridge exceptions health_check http_client_pool inn_extended inn_rules llm_integration
logging_config main metrics mineru_client network_security pdf_parser_router pending_workflow
pk_terminology quality_scorer query rate_limiter report_generator report_renderer_html report_structure
reviewed_evidence_compiler runtime_candidate_ledger server single_source_analyzer source_health_monitor
task_lifecycle task_queue_persistent translation_quality validation runtime_source_documents pdf_report_policy'''.split()
PACKAGES = ('sources','parser','sources_data','quality_pipeline','routes','reference_library','utils','prompts','models')
WORKFLOW_SCRIPTS = ('collect_pubmed_corpus.py','health_canada_pilot.py','pending_workflow_cli.py',
                    'extract_reference_word.py','ocr_local_images.ps1','import_reference_library.py',
                    'build_reference_navigation.py')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copied(source, target):
    if source.is_symlink() or getattr(source.stat(),'st_file_attributes',0) & 0x400:
        raise ValueError('Build inputs must not contain links/reparse points: '+str(source))
    if not source.is_file(): raise ValueError('Missing explicit build input: '+str(source))
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,target)


def copy_tree(source, target, *, include=lambda p: True):
    if not source.is_dir() or source.is_symlink(): raise ValueError('Build input directory missing or linked: '+str(source))
    for p in sorted(source.rglob('*')):
        if p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0) & 0x400:
            raise ValueError('Build input contains a link')
        if p.is_file() and include(p): copied(p,target/p.relative_to(source))


def git_binding(repo, revision, relative, shipped):
    """Apply the repository's own attributes before comparing the frozen blob."""
    expected=subprocess.check_output(['git','rev-parse',revision+':'+relative],cwd=repo,text=True).strip()
    actual=subprocess.check_output(['git','hash-object','--path='+relative,str(shipped)],cwd=repo,text=True).strip()
    if actual!=expected:raise ValueError('Working input differs from frozen source revision: '+relative)
    return {'path':relative,'git_blob':expected,'shipped_sha256':sha(shipped)}


def build(repo, inputs, dist, output, revision, *, archive=False):
    repo, inputs, dist, output = [Path(p).resolve() for p in (repo,inputs,dist,output)]
    if output.exists(): raise ValueError('Release output must be new; never overwrite a used copy')
    if not (len(revision)==40 and all(c in '0123456789abcdef' for c in revision)):
        raise ValueError('Explicit source revision is required')
    if not (dist/'index.html').is_file(): raise ValueError('Production frontend index.html missing')
    output.mkdir(parents=True)
    program=output/'program'
    for module in ROOT_MODULES: copied(repo/(module+'.py'),program/(module+'.py'))
    for package in PACKAGES:
        for p in (repo/package).rglob('*'):
            if p.is_file() and p.suffix in ('.py','.yaml','.yml') and '__pycache__' not in p.parts:
                copied(p,program/p.relative_to(repo))
    for rel in ('VERSION','logging.ini'):
        copied(repo/rel,program/rel)
    copy_tree(repo/'reference_library/web',program/'reference_library/web')
    for name in WORKFLOW_SCRIPTS:
        copied(repo/'scripts'/name,program/'scripts'/name)
    for folder in ('scripts','config'):
        for p in (repo/'.agents/skills/drug-research-report'/folder).glob('*'):
            if p.is_file() and p.suffix in ('.py','.json'):
                copied(p,program/p.relative_to(repo))
    for skill in ('drug-research-report','drug-research-zh'):
        for p in (repo/'.agents/skills'/skill/'references').glob('*.md'):
            copied(p,program/p.relative_to(repo))
    copy_tree(dist,program/'dist')
    for name in ('__init__.py','launcher.py','application.py','README_使用说明.html'):
        copied(repo/'portable'/name,output/'portable'/name)
    for name in ('启动Matrix.bat','停止Matrix.bat','自检Matrix.bat','配置模型.bat'):
        copied(repo/'portable'/name,output/name)
    for name in ('SYNTHETIC_candidate_dossier.json','README_公开示例.txt'):
        copied(repo/'portable/examples'/name,output/'portable/examples'/name)
    copied(repo/'portable/README_使用说明.html',output/'使用说明.html')
    (output/'VERSION').write_text('2026.10.08-portable.1\n',encoding='utf-8')
    copy_tree(inputs/'runtime',output/'runtime',include=lambda p:'__pycache__' not in p.parts and p.suffix!='.pyc')
    # Only the headless browser actually used by every shipped source adapter.
    copy_tree(inputs/'browsers/chromium_headless_shell-1243',output/'browsers/chromium_headless_shell-1243')
    deps=deepcopy(json.loads((inputs/'dependencies.json').read_text(encoding='utf-8')))
    for dep in deps:
        new=[]
        for index, rel in enumerate(dep['license_files']):
            source=output/rel
            name=''.join(c if c.isalnum() or c in '._-' else '_' for c in dep['name']+'-'+dep['version'])
            destination=Path('LICENSES/python')/name/(str(index)+'_'+source.name)
            copied(source,output/destination); new.append(destination.as_posix())
        dep['license_files']=new
    frontend=json.loads((inputs/'frontend-licenses/inventory.json').read_text(encoding='utf-8'))
    if not all(x.get('license_files') for x in frontend): raise ValueError('Frontend license acquisition incomplete')
    for row in frontend:
        for rel in row['license_files']:
            prefix='LICENSES/frontend/'
            if not rel.startswith(prefix) or '..' in Path(rel).parts: raise ValueError('Unsafe frontend license path')
            copied(inputs/'frontend-licenses'/rel.removeprefix(prefix),output/rel)
        if not all((output/p).is_file() and (output/p).stat().st_size for p in row['license_files']):
            raise ValueError('Missing retained frontend license '+row['name'])
    for name in ('inventory.json','license_sources.json','SUPPLEMENT_SOURCE_NOTES.txt'):
        copied(inputs/'frontend-licenses'/name,output/'LICENSES/frontend'/name)
    bindings=[]
    for p in sorted(program.rglob('*')):
        if p.is_file() and not p.is_relative_to(program/'dist'):
            bindings.append(git_binding(repo,revision,p.relative_to(program).as_posix(),p))
    for p in sorted((output/'portable').rglob('*')):
        if p.is_file():bindings.append(git_binding(repo,revision,p.relative_to(output).as_posix(),p))
    for name in ('启动Matrix.bat','停止Matrix.bat','自检Matrix.bat','配置模型.bat'):
        bindings.append(git_binding(repo,revision,'portable/'+name,output/name))
    ui_bindings=[]
    # This sibling record is produced by the isolated frozen frontend build.
    frontend_record=dist.parents[1]/'run_result.json'
    if not frontend_record.is_file():raise ValueError('Frozen frontend build record missing')
    for folder in ('src','public'):
        for p in sorted((repo/'pharmaintel-ui'/folder).rglob('*')):
            if p.is_file() and p.suffix not in ('.pyc',):
                ui_bindings.append(git_binding(repo,revision,p.relative_to(repo).as_posix(),p))
    for name in ('package.json','pnpm-lock.yaml','vite.config.ts','tsconfig.app.json','tsconfig.node.json'):
        p=repo/'pharmaintel-ui'/name
        ui_bindings.append(git_binding(repo,revision,p.relative_to(repo).as_posix(),p))
    pm={'schema_version':'1.0','files':[{'path':p.relative_to(program).as_posix(),'size':p.stat().st_size,'sha256':sha(p)}
             for p in sorted(program.rglob('*')) if p.is_file()]}
    (output/'program_manifest.json').write_text(json.dumps(pm,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    origin=json.loads((inputs/'python_origin.json').read_text(encoding='utf-8'))
    manifest={'schema_version':'1.0','build_version':'2026.10.08-portable.1',
      'core_version':(repo/'VERSION').read_text(encoding='utf-8').strip(),
      'source':{'repository':'https://github.com/pharmaxi/matrix','revision':revision,
      'verified_optimization_baseline':'d1ca8cf4e9e4d92c1ad9d562d1a42d8d5678fd1e',
      'baseline_business':'a4a33e1ade938e6c013d3cadf7435cbb6f938a22'},
      'runtime':{'python':{'version':'3.13.16','architecture':'x64','source_url':origin['url'],
           'archive_sha256':origin['sha256_actual'],'license_files':['runtime/LICENSE.txt']},
         'browser':json.loads((inputs/'browser_origin.json').read_text(encoding='utf-8'))},
      'dependencies':deps,'frontend_dependencies':frontend,'human_approved':False,
      'first_party_git_bindings':bindings,'frontend_git_bindings':ui_bindings,
      'frontend_build_record_sha256':sha(frontend_record),
      'build_scope':'Windows10/11 x64 internal colleague candidate; no personal history/data/keys; not clinical approval',
      'files':[{'path':p.relative_to(output).as_posix(),'size':p.stat().st_size,'sha256':sha(p)}
             for p in sorted(output.rglob('*')) if p.is_file()]}
    (output/'distribution_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    result={'directory':str(output),'files':len(manifest['files']),'program_files':len(pm['files'])}
    if archive:
        target=output.with_suffix('.zip')
        if target.exists(): raise ValueError('Release ZIP already exists')
        with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for p in sorted(output.rglob('*')):
                if p.is_file(): z.write(p,p.relative_to(output).as_posix())
        result.update(zip=str(target),zip_bytes=target.stat().st_size,zip_sha256=sha(target))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('repo','inputs','dist','output','revision'): parser.add_argument('--'+name,required=True)
    parser.add_argument('--archive',action='store_true')
    args=vars(parser.parse_args()); print(json.dumps(build(**args),ensure_ascii=False))


if __name__=='__main__': main()
