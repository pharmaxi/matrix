"""Packaging supervision boundaries; synthetic data, no source/model network."""
import asyncio
import hashlib
import json
from pathlib import Path

import pytest

from portable.application import LocalApplication, build_application
from portable.launcher import (PortableError, SETTINGS_TEMPLATE, child_environment,
                               load_settings, manifest_files, prepare_workspace,
                               read_state, SCHEMA)


@pytest.fixture
def package(tmp_path):
    root = tmp_path / "中文 空格 portable"
    program = root / "program"
    program.mkdir(parents=True)
    files = {"server.py": b"# synthetic existing server fixture\n",
             "config.py": b"# synthetic config fixture\n",
             "dist/index.html": b"<title>SYNTHETIC</title>"}
    rows = []
    for name, content in files.items():
        path = program / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        rows.append({"path": name, "size": len(content), "sha256": hashlib.sha256(content).hexdigest()})
    (root / "program_manifest.json").write_text(json.dumps({"schema_version": 1, "files": rows}), encoding="utf-8")
    return root


def test_verified_copy_uses_chinese_space_path_and_separate_empty_library(package):
    workspace, digest = prepare_workspace(package)
    assert workspace == package / "data" / "workspace" / digest
    assert (workspace / "server.py").read_bytes() == (package / "program/server.py").read_bytes()
    assert not (package / "program/data").exists()
    library = json.loads((package / "data/user-library/catalog.json").read_text())
    assert library["files"] == []
    assert prepare_workspace(package) == (workspace, digest)


@pytest.mark.parametrize("name", ["../secret", "/absolute", "C:/private", "a\\file", ".env",
                                  "a/.git/config", "a//file", "a/./file", ".", "file.", "file ", "CON.py"])
def test_manifest_rejects_ambiguous_or_private_paths(package, name):
    manifest = json.loads((package / "program_manifest.json").read_text())
    manifest["files"].append({"path": name, "size": 0, "sha256": "0" * 64})
    (package / "program_manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(PortableError):
        manifest_files(package)


def test_changed_source_or_changed_workspace_is_refused(package):
    workspace, _ = prepare_workspace(package)
    (workspace / "server.py").write_text("# tampered", encoding="utf-8")
    with pytest.raises(PortableError, match="变化|校验"):
        prepare_workspace(package)


def test_stray_dotenv_cannot_override_disabled_model(package):
    workspace, _ = prepare_workspace(package)
    (workspace / ".env").write_text("ENABLE_LLM=true", encoding="utf-8")
    with pytest.raises(PortableError, match=".env"):
        prepare_workspace(package)


def test_empty_settings_and_environment_do_not_inherit_keys_or_runtime_paths(package, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "DO-NOT-INHERIT")
    monkeypatch.setenv("ENABLE_LLM", "true")
    monkeypatch.setenv("PYTHONPATH", "private-code")
    monkeypatch.setenv("MATRIX_REFERENCE_ROOT", "private-library")
    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://private.example.invalid")
    monkeypatch.setenv("HTTPS_PROXY", "https://secret:password@proxy.invalid")
    env = child_environment(package, load_settings(package))
    assert env["ENABLE_LLM"] == "false" and env["ENABLE_TRANSLATION"] == "false"
    assert env["OPENAI_API_KEY"] == ""
    assert "PYTHONPATH" not in env and "HTTPS_PROXY" not in env and "ALERT_WEBHOOK_URL" not in env
    assert env["HOST"] == "127.0.0.1" and env["ALERT_ENABLED"] == "false"
    assert env["MATRIX_REFERENCE_ROOT"] == str(package / "data/user-library")
    assert env["MATRIX_BROWSER_CHANNEL"] == "chromium"


def test_saved_key_is_unavailable_until_explicit_enable(package):
    (package / "data").mkdir()
    values = dict(SETTINGS_TEMPLATE, OPENAI_API_KEY="SYNTHETIC-KEY-ONLY")
    path = package / "data/settings.json"
    path.write_text(json.dumps(values))
    assert child_environment(package, load_settings(package))["OPENAI_API_KEY"] == ""
    values["ENABLE_LLM"] = True
    values["OPENAI_MODEL"] = "SYNTHETIC-MODEL"
    values["ANTHROPIC_API_KEY"] = "SYNTHETIC-UNSELECTED-KEY"
    path.write_text(json.dumps(values))
    environment = child_environment(package, load_settings(package))
    assert environment["OPENAI_API_KEY"] == "SYNTHETIC-KEY-ONLY"
    assert environment["ANTHROPIC_API_KEY"] == ""


@pytest.mark.parametrize("changes", [{"ENABLE_LLM": "false"}, {"ENABLE_LLM": True},
    {"ENABLE_TRANSLATION": True}, {"LLM_PROVIDER": "unknown"}, {"HOST": "0.0.0.0"},
    {"OPENAI_BASE_URL": "http://plain.invalid/v1"}, {"OPENAI_BASE_URL": "https://u:p@private.invalid"},
    {"schema_version": True}, {"OPENAI_API_KEY": "secret\nmore"}])
def test_invalid_or_unapproved_settings_refused_without_values(package, changes):
    (package / "data").mkdir()
    (package / "data/settings.json").write_text(json.dumps(dict(SETTINGS_TEMPLATE, **changes)))
    with pytest.raises(PortableError) as caught:
        load_settings(package)
    assert "secret" not in str(caught.value) and "u:p" not in str(caught.value)


async def invoke(application, *, path="/api/test", method="GET", headers=None,
                 client="127.0.0.1", body=b"", disconnect_after_request=False):
    events = []
    delivered = False
    response_complete = asyncio.Event()
    async def receive():
        nonlocal delivered
        if delivered:
            # A consumed request body is not a disconnected client. In
            # particular FileResponse may listen here while sending the file.
            if not disconnect_after_request:
                await response_complete.wait()
            return {"type": "http.disconnect"}
        delivered = True
        return {"type": "http.request", "body": body, "more_body": False}
    async def send(event):
        events.append(event)
        if event["type"] == "http.response.body" and not event.get("more_body", False):
            response_complete.set()
    scope = {"type": "http", "method": method, "path": path, "client": (client, 12345),
             "http_version": "1.1", "scheme": "http", "query_string": b"", "root_path": "",
             "server": ("127.0.0.1", 54321), "asgi": {"version": "3.0"},
             "headers": headers if headers is not None else [(b"host", b"127.0.0.1:54321")]}
    await application(scope, receive, send)
    return events[0]["status"], b"".join(e.get("body", b"") for e in events)


def test_request_end_keeps_response_transport_open_until_final_body():
    async def stream(scope, receive, send):
        assert "http.response.pathsend" not in scope.get("extensions", {})
        assert await receive() == {"type": "http.request", "body": b"request", "more_body": False}
        listening = asyncio.Event()
        async def watch_disconnect():
            listening.set()
            return await receive()
        listener = asyncio.create_task(watch_disconnect())
        await listening.wait()
        try:
            # The listener has entered receive, but must not cancel a response
            # merely because the request had no more body to upload.
            assert not listener.done()
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"first-", "more_body": True})
            assert not listener.done()
            await send({"type": "http.response.body", "body": b"last", "more_body": False})
            assert await listener == {"type": "http.disconnect"}
        finally:
            if not listener.done():
                listener.cancel()
                await asyncio.gather(listener, return_exceptions=True)
    assert asyncio.run(invoke(stream, body=b"request")) == (200, b"first-last")


def test_explicit_client_disconnect_can_cancel_response_before_body():
    async def cancelled_stream(scope, receive, send):
        assert (await receive())["type"] == "http.request"
        await send({"type": "http.response.start", "status": 200, "headers": []})
        assert await receive() == {"type": "http.disconnect"}
        # An actual disconnected client need not receive a final response body.
    assert asyncio.run(invoke(cancelled_stream, disconnect_after_request=True)) == (200, b"")


@pytest.fixture
def application(tmp_path):
    async def core(scope, receive, send):
        await send({"type": "http.response.start", "status": 202, "headers": []})
        await send({"type": "http.response.body", "body": b"existing-api"})
    state = {"port": 54321, "pid": 123, "instance_id": "synthetic-run", "control_token": "synthetic-token",
             "program_manifest_sha256": "0" * 64}
    return LocalApplication(core, tmp_path, state, SETTINGS_TEMPLATE)


def test_same_origin_keeps_original_api(application):
    assert asyncio.run(invoke(application)) == (202, b"existing-api")


@pytest.mark.parametrize("headers,client", [
    ([(b"host", b"malicious.invalid:54321")], "127.0.0.1"),
    ([(b"host", b"127.0.0.1:54321"), (b"origin", b"https://evil.invalid")], "127.0.0.1"),
    ([(b"host", b"127.0.0.1:54321"), (b"origin", b"null")], "127.0.0.1"),
    ([(b"host", b"127.0.0.1:54321"), (b"sec-fetch-site", b"cross-site")], "127.0.0.1"),
    ([(b"host", b"127.0.0.1:54321"), (b"host", b"evil.invalid")], "127.0.0.1"),
    ([(b"host", b"127.0.0.1:54321")], "192.168.1.12")])
def test_loopback_origin_rebinding_and_cross_site_refused(application, headers, client):
    status, _ = asyncio.run(invoke(application, headers=headers, client=client))
    assert status == 403


def test_stop_only_accepts_this_instance_capability(application):
    stopped = []
    application.stop_callback = lambda: stopped.append(True)
    value = {"pid": 123, "instance_id": "synthetic-run", "control_token": "wrong", "action": "stop"}
    assert asyncio.run(invoke(application, path="/portable/control", method="POST",
                              body=json.dumps(value).encode()))[0] == 403
    assert stopped == []
    value["control_token"] = "synthetic-token"
    assert asyncio.run(invoke(application, path="/portable/control", method="POST",
                              body=json.dumps(value).encode()))[0] == 200
    assert stopped == [True]
    status, raw = asyncio.run(invoke(application, path="/portable/status"))
    assert status == 200 and b"synthetic-token" not in raw
    assert json.loads(raw)["actual_user_acceptance"] == "not_executed"


def test_stop_body_bound(application):
    assert asyncio.run(invoke(application, path="/portable/control", method="POST", body=b"x" * 4097))[0] == 413


def test_public_example_is_only_explicit_synthetic_dossier(application):
    examples = application.root / "portable" / "examples"
    examples.mkdir(parents=True)
    dossier = {"kind": "reviewed_evidence_dossier", "drug": "SYNTHETIC", "sources": []}
    (examples / "SYNTHETIC_candidate_dossier.json").write_text(json.dumps(dossier))
    (examples / "PRIVATE_candidate_dossier.json").write_text("{}")
    _, raw = asyncio.run(invoke(application, path="/portable/examples"))
    assert json.loads(raw)["items"] == [{"name": "SYNTHETIC_candidate_dossier.json"}]
    status, raw = asyncio.run(invoke(application, path="/portable/examples/SYNTHETIC_candidate_dossier.json"))
    assert status == 200
    assert json.loads(raw) == {"drug_name": "SYNTHETIC", "format": "zip", "include_llm_report": False,
                              "reviewed_evidence_dossier": dossier}
    assert asyncio.run(invoke(application, path="/portable/examples/../data/settings.json"))[0] == 404


def test_static_mount_moves_behind_existing_api_without_core_edit(tmp_path, monkeypatch):
    import types
    import sys
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Mount, Route
    from starlette.staticfiles import StaticFiles
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<title>SYNTHETIC real static page</title>", encoding="utf-8")
    async def api(request):
        return JSONResponse({"existing": True})
    app = Starlette(routes=[Mount("/", app=StaticFiles(directory=dist, html=True)),
                            Route("/", api), Route("/api/test", api)])
    original = app.routes[-1]
    monkeypatch.setitem(sys.modules, "server", types.SimpleNamespace(app=app))
    state = {"port": 54321}
    wrapper = build_application(tmp_path, tmp_path, state, SETTINGS_TEMPLATE)
    assert wrapper.app.routes[0] is original
    assert isinstance(wrapper.app.routes[-1], Mount)
    status, raw = asyncio.run(invoke(wrapper, path="/"))
    assert status == 200 and raw == (dist / "index.html").read_bytes()
    status, raw = asyncio.run(invoke(wrapper, path="/api/test"))
    assert status == 200 and json.loads(raw) == {"existing": True}
    status, raw = asyncio.run(invoke(wrapper, path="/missing-static-file.js"))
    assert status == 404 and raw == b"Not Found"


def test_landing_api_alone_cannot_claim_usable_release_without_frontend(tmp_path):
    with pytest.raises(ValueError, match="dist/index.html"):
        build_application(tmp_path, tmp_path, {"port": 54321}, SETTINGS_TEMPLATE)


def test_state_never_points_stop_at_non_loopback_address(package):
    (package / "data").mkdir()
    state = {"schema": SCHEMA, "port": 70000, "instance_id": "x", "control_token": "y", "pid": 123}
    (package / "data/state.json").write_text(json.dumps(state))
    assert read_state(package) is None


def test_child_command_forces_utf8_under_isolated_python(package, monkeypatch):
    import portable.launcher as launcher
    runtime = package / "runtime"
    runtime.mkdir()
    (runtime / "python.exe").write_bytes(b"SYNTHETIC-NOT-EXECUTED")
    captured = []
    class FakeProcess:
        def poll(self):
            return None
    def fake_spawn(command, **kwargs):
        captured.append(command)
        state = {"schema": SCHEMA, "port": 54321, "pid": 123,
                 "instance_id": command[command.index("--instance") + 1], "control_token": "synthetic-only"}
        launcher.atomic_json(package / "data/state.json", state)
        return FakeProcess()
    monkeypatch.setattr(launcher.subprocess, "Popen", fake_spawn)
    monkeypatch.setattr(launcher, "request_control", lambda state: {"status": "running"})
    launcher.start(package, open_browser=False)
    command = captured[0]
    assert command[1:5] == ["-I", "-X", "utf8", "-B"]


@pytest.mark.parametrize("name", ["启动Matrix.bat", "停止Matrix.bat", "自检Matrix.bat", "配置模型.bat"])
def test_windows_entry_forces_utf8_under_isolated_python(name):
    source = Path(__file__).resolve().parents[2] / "portable" / name
    text = source.read_text(encoding="utf-8")
    assert '"%~dp0runtime\\python.exe" -I -X utf8 -B ' in text


def test_landing_keeps_json_in_collapsed_technical_records():
    from html.parser import HTMLParser
    from portable.application import LANDING, LANDING_JS
    class Structure(HTMLParser):
        def __init__(self):
            super().__init__()
            self.details = 0
            self.pre = []
            self.human_status = []
        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if tag == "details":
                assert "open" not in attributes
                self.details += 1
            if tag == "pre":
                self.pre.append((attributes.get("id"), self.details > 0))
            if tag == "p" and attributes.get("id") in ("run-state", "example-result"):
                self.human_status.append(attributes["id"])
        def handle_endtag(self, tag):
            if tag == "details":
                self.details -= 1
    structure = Structure()
    structure.feed(LANDING)
    assert structure.pre == [("status-record", True), ("example-record", True)]
    assert structure.human_status == ["run-state", "example-result"]
    assert "合成示例生成成功" in LANDING_JS and "报告生成未完成" in LANDING_JS
    assert "已启动 · 仅在本机运行" in LANDING_JS and "本机资料库为空" in LANDING_JS
    assert "record('example-record',state)" in LANDING_JS
    assert "evidence_download_url||state.candidate_download_url||state.download_url" in LANDING_JS


def test_landing_status_versions_and_library_count_do_not_expose_catalog(application):
    root = application.root
    (root / "distribution_manifest.json").write_text(json.dumps({
        "build_version": "2026.10.08-portable.1", "source": {"revision": "1" * 40}}))
    library = root / "data/user-library"
    library.mkdir(parents=True)
    (library / "catalog.json").write_text(json.dumps({"schema_version": 1, "catalog_version": "fixture", "sources": [], "files": [],
        "topics": [], "unclosed_items": [], "private_note": "PRIVATE-NOT-DISPLAYED"}))
    wrapped = LocalApplication(application.app, root, application.state, application.settings, core_version="0.5.0")
    status, raw = asyncio.run(invoke(wrapped, path="/portable/status"))
    value = json.loads(raw)
    assert status == 200 and value["release_version"] == "2026.10.08-portable.1"
    assert value["core_version"] == "0.5.0" and value["library_file_count"] == 0
    assert value["library_status"] == "available"
    assert value["source_revision"] == "1" * 40
    assert b"PRIVATE-NOT-DISPLAYED" not in raw and b"synthetic-token" not in raw
    assert value["professional_approved"] is False


def test_invalid_library_is_unavailable_not_false_empty(application):
    assert application.library_summary() == ("unavailable", None)
