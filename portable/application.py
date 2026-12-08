"""Same-origin local wrapper around the existing Matrix API and built frontend."""
from __future__ import annotations

import hmac
import hashlib
import json
from pathlib import Path

LANDING = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Matrix 本机便携版</title><style>body{font:17px/1.7 system-ui,sans-serif;max-width:880px;
margin:40px auto;padding:0 24px;color:#172554;background:#f8fafc}a{color:#075985}
.card{background:white;border:1px solid #cbd5e1;border-radius:12px;padding:20px;margin:20px 0}
button{padding:10px 18px;background:#075985;color:white;border:0;border-radius:7px;cursor:pointer}
button:disabled{opacity:.6;cursor:wait}details{margin-top:14px}summary{cursor:pointer;color:#475569}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}#run-state{font-weight:600;color:#166534}</style>
<h1>Matrix 本机便携版</h1><p>在本机浏览器中使用药物调研、候选证据整理与报告导出。</p>
<div class="card"><h2>本机状态</h2><p id="run-state" aria-live="polite">正在读取服务状态…</p>
<p id="version-state"></p><p id="model-state"></p><p id="library-state"></p>
<p>数据位置：本解压目录的 <strong>data/</strong>。</p>
<details><summary>查看技术记录</summary><pre id="status-record">读取中…</pre></details></div>
<div class="card"><h2>开始工作</h2><p><a href="/">打开药物查询工作台</a> ·
<a href="/library">打开本机资料查阅</a> · <a href="/docs">查看 API</a></p>
<p>在线检索需要网络。默认未启用模型和模型翻译；如需使用，关闭服务后运行“配置模型.bat”，
自行填写密钥并显式开启，然后重新启动。未开启时只能使用原有无模型整理输出。</p>
<p>本包不含个人历史报告、旧证据库或账号。空资料库表示尚未配置本机资料，不表示无适用指南。</p></div>
<div class="card"><h2>公开合成示例</h2><p>演示使用原有报告 API 和导出器；
示例明确标为 SYNTHETIC，不含真实药物临床证据，不代表专业或真人验收。</p>
<div id="examples">正在检查示例…</div><p id="example-result" aria-live="polite"></p>
<div id="example-download"></div><details><summary>查看技术记录</summary><pre id="example-record">尚未运行示例。</pre></details></div>
<p>停止请运行“停止Matrix.bat”。所有查询、报告、密钥和运行日志均保存在本解压目录的 data/。
发给同事请发送原始发行 ZIP；不要重新压缩已使用目录。</p>
<script src="/portable/landing.js"></script></html>"""

LANDING_JS = """const element=id=>document.getElementById(id);
const record=(id,value)=>{element(id).textContent=JSON.stringify(value,null,2)};
async function readJSON(url,options){let response=await fetch(url,options);let value=await response.json();
if(!response.ok){let error=new Error('本机接口未完成请求');error.record=value;throw error}return value}
async function updateStatus(){let state=await readJSON('/portable/status');record('status-record',state);
element('run-state').textContent='已启动 · 仅在本机运行';
element('version-state').textContent='发行版本：'+state.release_version+' · 核心版本：'+state.core_version;
element('model-state').textContent=state.llm_enabled?'模型已启用；翻译'+(state.translation_enabled?'已启用':'关闭'):
'模型关闭 · 模型翻译关闭（默认不调用付费模型）';
element('library-state').textContent=state.library_status==='available'?
(state.library_file_count?'本机资料库已登记 '+state.library_file_count+' 份文件。':'本机资料库为空，可先使用在线查询。'):
'本机资料库尚未配置或不可用，请查看技术记录。'}
async function runExample(name,button){let out=element('example-result');button.disabled=true;
element('example-download').textContent='';out.textContent='正在生成公开合成报告，请稍候…';
try{let token=await readJSON('/api/csrf-token');
let payload=await readJSON('/portable/examples/'+encodeURIComponent(name));
let result=await readJSON('/api/reports/generate',{method:'POST',headers:{'Content-Type':'application/json',
'X-CSRF-Token':token.csrf_token},body:JSON.stringify(payload)});record('example-record',result);
for(let i=0;i<240;i++){await new Promise(resolve=>setTimeout(resolve,500));
let state=await readJSON('/api/reports/status/'+encodeURIComponent(result.task_id));record('example-record',state);
if(state.status==='failed'||state.status==='error'){out.textContent='报告生成未完成，请展开技术记录查看原因。';return}
if(state.status==='completed'||state.status==='done'){let href=state.evidence_download_url||state.candidate_download_url||state.download_url;
if(!href){out.textContent='报告已生成，但下载地址尚未就绪；请查看技术记录。';return}
out.textContent='合成示例生成成功。可下载完整报告与证据包。';let link=document.createElement('a');
link.href=href;link.textContent='下载本次合成示例报告与证据包';element('example-download').appendChild(link);return}
out.textContent='正在生成公开合成报告'+(Number.isFinite(state.progress)?'（'+state.progress+'%）':'')+'，请稍候…'}
out.textContent='任务仍在处理中；当前状态已保留在技术记录中。'}
catch(error){out.textContent='示例未完成，请先检查本机服务；详细原因见技术记录。';
record('example-record',error.record||{error:error.message})}finally{button.disabled=false}}
async function examples(){let root=element('examples');let data=await readJSON('/portable/examples');root.textContent='';
for(let item of data.items){let button=document.createElement('button');button.textContent='生成公开合成报告';
button.onclick=()=>runExample(item.name,button);root.appendChild(button)}
if(!data.items.length)root.textContent='本发行包未附可运行示例。'}
updateStatus().catch(()=>element('run-state').textContent='本机服务状态读取失败，请运行自检或重新启动。');
examples().catch(()=>element('examples').textContent='示例列表读取失败，请运行自检。');"""


class LocalApplication:
    def __init__(self, app, root: Path, state: dict, settings: dict, core_version: str = "unknown"):
        self.app, self.root, self.state, self.settings = app, root, state, settings
        self.stop_callback = lambda: None
        self.host = "127.0.0.1:" + str(state["port"])
        self.origin = "http://" + self.host
        self.core_version = core_version
        self.release_version = "开发核验版"
        self.source_revision = None
        self.distribution_manifest_sha256 = None
        manifest = root / "distribution_manifest.json"
        try:
            if manifest.stat().st_size <= 4_000_000:
                raw = manifest.read_bytes()
                value = json.loads(raw)
                self.release_version = str(value.get("build_version") or "未登记发行版本")
                self.source_revision = value.get("source", {}).get("revision")
                self.distribution_manifest_sha256 = hashlib.sha256(raw).hexdigest()
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def library_summary(self):
        configured = self.settings.get("REFERENCE_LIBRARY_ROOT", "")
        path = (Path(configured) if configured else self.root / "data" / "user-library") / "catalog.json"
        try:
            if path.stat().st_size <= 32_000_000:
                from reference_library.catalog import ReferenceLibrary
                library = ReferenceLibrary(path.parent)
                library.stats()
                library.search(limit=1)
                return "available", len(library.files)
        except (OSError, ValueError, TypeError, KeyError):
            pass
        return "unavailable", None

    async def respond(self, send, status: int, value, content_type: str = "application/json; charset=utf-8"):
        body = value.encode("utf-8") if isinstance(value, str) else json.dumps(value, ensure_ascii=False).encode()
        headers = [(b"content-type", content_type.encode()), (b"content-length", str(len(body)).encode()),
                   (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff"),
                   (b"x-frame-options", b"DENY"),
                   (b"content-security-policy", b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")]
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            return
        headers = {}
        for key, value in scope.get("headers", []):
            key = key.decode("latin1").lower()
            if key in headers and key in ("host", "origin", "sec-fetch-site"):
                return await self.respond(send, 403, {"error": "local_origin_required"})
            headers[key] = value.decode("latin1")
        client = scope.get("client")
        if (not client or client[0] != "127.0.0.1" or headers.get("host") != self.host
                or headers.get("origin") not in (None, self.origin)
                or headers.get("sec-fetch-site") == "cross-site"):
            return await self.respond(send, 403, {"error": "local_origin_required"})
        path, method = scope["path"], scope["method"]
        if path == "/portable/start" and method == "GET":
            return await self.respond(send, 200, LANDING, "text/html; charset=utf-8")
        if path == "/portable/landing.js" and method == "GET":
            return await self.respond(send, 200, LANDING_JS, "application/javascript; charset=utf-8")
        if path == "/portable/status" and method == "GET":
            library_status, library_count = self.library_summary()
            return await self.respond(send, 200, {"status": "running", "instance_id": self.state["instance_id"],
                "pid": self.state["pid"], "address": self.origin,
                "program_manifest_sha256": self.state["program_manifest_sha256"],
                "llm_enabled": self.settings["ENABLE_LLM"],
                "translation_enabled": self.settings["ENABLE_TRANSLATION"],
                "release_version": self.release_version, "core_version": self.core_version,
                "source_revision": self.source_revision,
                "distribution_manifest_sha256": self.distribution_manifest_sha256,
                "library_status": library_status, "library_file_count": library_count,
                "data_directory": "data/（只在当前解压目录）",
                "library_scope": "已显式连接既有指南目录，原件只读；索引与运行数据仍独立" if self.settings.get("REFERENCE_LIBRARY_ROOT") else "本机独立资料库，初始为空",
                "github_original_links": bool(self.settings.get("REFERENCE_GITHUB_REPOSITORY")),
                "professional_approved": False, "actual_user_acceptance": "not_executed"})
        if path == "/portable/control" and method == "POST":
            raw = bytearray()
            while True:
                event = await receive()
                if event["type"] != "http.request":
                    return await self.respond(send, 400, {"error": "invalid_control_request"})
                raw.extend(event.get("body", b""))
                if len(raw) > 4096:
                    return await self.respond(send, 413, {"error": "invalid_control_request"})
                if not event.get("more_body"):
                    break
            try:
                value = json.loads(raw)
                valid = (isinstance(value, dict) and value.get("pid") == self.state["pid"]
                    and value.get("instance_id") == self.state["instance_id"]
                    and isinstance(value.get("control_token"), str)
                    and hmac.compare_digest(value["control_token"], self.state["control_token"])
                    and value.get("action") in ("status", "stop"))
            except (ValueError, TypeError):
                valid = False
            if not valid:
                return await self.respond(send, 403, {"error": "unconfirmed_instance"})
            result = {"instance_id": self.state["instance_id"], "pid": self.state["pid"],
                      "status": "stopping" if value["action"] == "stop" else "running"}
            await self.respond(send, 200, result)
            if value["action"] == "stop":
                self.stop_callback()
            return
        if path == "/portable/examples" and method == "GET":
            return await self.respond(send, 200, {"items": [{"name": p.name} for p in self.examples()]})
        if path.startswith("/portable/examples/") and method == "GET":
            name = path.removeprefix("/portable/examples/")
            matches = [p for p in self.examples() if p.name == name]
            if len(matches) != 1:
                return await self.respond(send, 404, {"error": "example_not_found"})
            dossier = json.loads(matches[0].read_text(encoding="utf-8"))
            if dossier.get("drug") != "SYNTHETIC" or dossier.get("kind") != "reviewed_evidence_dossier":
                return await self.respond(send, 409, {"error": "synthetic_example_identity_changed"})
            return await self.respond(send, 200, {"drug_name": "SYNTHETIC", "format": "zip",
                "include_llm_report": False, "reviewed_evidence_dossier": dossier})
        if path.startswith("/portable/"):
            return await self.respond(send, 404, {"error": "not_found"})
        return await self.app(scope, receive, send)

    def examples(self):
        directory = self.root / "portable" / "examples"
        # Only deliberately named public request examples, never arbitrary
        # local files or user data. The distribution manifest binds their bytes.
        if not directory.resolve().is_relative_to(self.root.resolve()):
            return []
        return sorted(p for p in directory.glob("SYNTHETIC*_candidate_dossier.json")
                      if p.is_file() and not p.is_symlink() and p.stat().st_size <= 2_000_000)


def build_application(root: Path, workspace: Path, state: dict, settings: dict) -> LocalApplication:
    frontend = workspace / "dist" / "index.html"
    if not frontend.is_file():
        # A running API/landing page is not a usable workstation. Incomplete
        # packaging must fail clearly, rather than silently serve a 404 root.
        raise ValueError("便携发行包缺少已构建前端 dist/index.html；请重新解压完整发行 ZIP。")
    import server
    from starlette.routing import Mount
    app = server.app
    # The legacy server registers its '/' static mount before API routes. Keep
    # the existing APIs and frontend, but put the catch-all mount last locally.
    static = [route for route in app.router.routes if isinstance(route, Mount) and route.path == ""]
    if not static:
        static = [route for route in app.router.routes if isinstance(route, Mount) and route.path == "/"]
    app.router.routes[:] = [route for route in app.router.routes if route not in static
                            and getattr(route, "path", None) != "/"] + static
    core_version = str(getattr(getattr(server, "config", None), "VERSION", "unknown"))
    return LocalApplication(app, root, state, settings, core_version=core_version)
