// Synthetic browser logic only; not GitHub login or human acceptance.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../../reference_library/web/index.html'), 'utf8');
const code = source.match(/<script>([\s\S]*?)<\/script>/)[1].replace('updateScope();load();loadCandidates();', '');
class Element {
  constructor(tag) { this.tag = tag; this.textContent = ''; this.children = []; this.value = ''; this.disabled = false; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren() { this.children = []; }
  addEventListener() {}
}
const ids = {};
for (const id of ['scope','q','topic','language','jurisdiction','kind','filter-note','candidate-state','candidate-option','results','status','error','previous','next','search','clear','example','inventory','github-state','gaps']) ids[id] = new Element('div');
const sandbox = { document: { getElementById: id => ids[id], createElement: tag => new Element(tag) }, location: { href: 'http://127.0.0.1:5000/library' }, URL, URLSearchParams, console };
vm.createContext(sandbox);vm.runInContext(code, sandbox);
function all(element) { return [element, ...element.children.flatMap(all)]; }
function text(element) { return all(element).map(e => e.textContent).join(''); }
const href = 'https://github.com/pharmaxi/matrix/blob/'+'f'.repeat(40)+'/reference_data/files/registered.pdf';
async function run() {
  const card = new Element('article');
  sandbox.originalActions(card, { local_file_available: true, download_href: '/api/library/files/SYN', github_original_href: href });
  assert.equal(all(card).filter(e => e.tag === 'a').length, 2);
  assert.ok(all(card).some(e => e.href === href && e.target === '_blank' && e.rel === 'noopener noreferrer'));
  assert.match(text(card), /本次列表仅检查文件存在/);
  assert.match(text(card), /私有库须登录有读取权限/);
  const missing = new Element('article');
  sandbox.originalActions(missing, { local_file_available: false, download_href: '/api/library/files/SYN', github_original_href: href });
  assert.equal(all(missing).filter(e => e.tag === 'a').length, 1);
  assert.match(text(missing), /本地原件当前不可用/);
  const unsafe = new Element('article');
  sandbox.originalActions(unsafe, { local_file_available: false, github_original_href: 'javascript:alert(1)' });
  assert.equal(all(unsafe).filter(e => e.tag === 'a').length, 0);
  ids.scope.value = 'metadata';ids.q.value = 'M10';
  sandbox.fetch = async () => ({ ok: true, json: async () => ({ status: 'success', total_hits: 1, items: [{ file_id: 'SYN', title: 'SYNTHETIC M10', local_file_available: false, github_original_href: href, download_href: '/api/library/files/SYN' }] }) });
  await sandbox.search();
  const heading = all(ids.results).find(e => e.tag === 'h2');
  assert.equal(all(heading).filter(e => e.tag === 'a').length, 0);
  assert.ok(all(ids.results).some(e => e.href === href));
  console.log('GitHub original UI contracts passed; no login or human acceptance asserted.');
}
run().catch(error => { console.error(error);process.exitCode = 1; });
