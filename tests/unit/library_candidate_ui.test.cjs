// Pure browser-logic contracts, synthetic data only; no browser or human acceptance.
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
function context() {
  for (const name of ['scope','q','topic','language','jurisdiction','kind','filter-note','candidate-state','candidate-option','results','status','error','previous','next','search','clear','example']) ids[name] = new Element('div');
  const calls = [];
  const sandbox = { document: { getElementById: id => ids[id], createElement: tag => new Element(tag) }, location: { href: 'https://example.test/library' }, URL, URLSearchParams, console };
  sandbox.fetch = async url => { calls.push(url); return { ok: true, json: async () => sandbox.response }; };
  vm.createContext(sandbox);vm.runInContext(code, sandbox);
  return { sandbox, calls };
}
function text(element) { return element.textContent + element.children.map(text).join(''); }
async function run() {
  const { sandbox, calls } = context();
  ids.scope.value = 'candidate'; ids.q.value = '储备溶液'; ids.topic.value = 'unused';
  sandbox.response = { status: 'success', total_hits: 1, has_more: false, coverage: { documents: 1, candidate_units: 2, extracted_locations: 1, requested_locations: 1 }, items: [{ file_id: 'SYN', title: '<script>synthetic</script>', download_href: '/api/library/files/SYN', matched_text_kind: 'candidate_translation', original_excerpt: 'original 5%', candidate_translation_excerpt: '候选5%', location: { kind: 'physical_pdf_page', page: 1 }, process: { ocr_performed: true, ocr_language: 'zh-Hans-CN', language_model_match: false }, issues: ['synthetic unresolved'], source_url: 'javascript:alert(1)' }] };
  sandbox.updateScope(); await sandbox.search();
  assert.match(calls[0], /^\/api\/library\/candidates\/search\?/); assert.doesNotMatch(calls[0], /topic|language|jurisdiction|kind=/);
  assert.equal(ids.topic.disabled, true);
  const result = text(ids.results);
  for (const expected of ['原文', '候选中文', 'original 5%', '候选5%', 'physical_pdf_page', 'pending', '否', 'synthetic unresolved']) {
    if (expected !== 'pending') assert.ok(result.includes(expected), expected);
  }
  assert.ok(result.includes('链接待核')); assert.doesNotMatch(result, /\[object Object\]/);
  assert.ok(result.includes('来源位置：原PDF物理第1页'));
  assert.match(text(ids.status), /不是全文识别完成率/);
  await ids.next.onclick();
  assert.equal(new URL('https://example.test'+calls.at(-1)).searchParams.get('offset'), '20');
  ids.q.value = '另一个关键词'; await ids.next.onclick();
  assert.equal(new URL('https://example.test'+calls.at(-1)).searchParams.get('offset'), '0');
  sandbox.response = { status: 'stale_index', note: 'bound data changed', items: [] }; await sandbox.search();
  assert.equal(ids.results.children.length, 0); assert.match(text(ids.error), /不可视作未检出/);
  sandbox.response = { status: 'not_found', total_hits: 0, items: [], has_more: false }; await sandbox.search();
  assert.match(text(ids.results), /没有检索同义词/);
  sandbox.response = { ready: false, status: 'not_configured', note: 'no explicit candidate configured' }; await sandbox.loadCandidates();
  assert.equal(ids['candidate-option'].disabled, true); assert.match(text(ids['candidate-state']), /no explicit/);
  sandbox.response = { ready: true, coverage: { documents: 1, candidate_units: 2 }, manifest_sha256: 'synthetic' }; await sandbox.loadCandidates();
  assert.equal(ids['candidate-option'].disabled, false); assert.match(text(ids['candidate-state']), /不是|不等于/);
  ids.scope.value = 'metadata';sandbox.updateScope();sandbox.response = { status: 'not_found', total_hits: 0, items: [] };await sandbox.search();
  assert.equal(ids.topic.disabled, false); assert.match(calls.at(-1), /\/api\/library\/search\?/); assert.match(calls.at(-1), /topic=unused/);
  console.log('Synthetic library UI contracts passed; no browser or human acceptance asserted.');
}
run().catch(error => { console.error(error);process.exitCode = 1; });
