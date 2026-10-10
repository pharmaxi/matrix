"""Standard-library supervisor for the separately packaged Matrix Windows app.

Only ``serve`` imports third-party packages. The shipped program is verified and
copied into this extracted package's data directory before the original server
is imported. Stop requests address a per-run capability, never a PID kill.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path, PurePosixPath

SCHEMA = "matrix-portable-state/v1"
SETTINGS_TEMPLATE = {
    "schema_version": 1, "ENABLE_LLM": False, "ENABLE_TRANSLATION": False,
    "LLM_PROVIDER": "openai", "OPENAI_MODEL": "", "OPENAI_API_KEY": "",
    "OPENAI_BASE_URL": "https://api.openai.com/v1", "MINIMAX_MODEL": "",
    "MINIMAX_API_KEY": "", "MINIMAX_BASE_URL": "https://api.minimax.chat/v1",
    "ANTHROPIC_MODEL": "", "ANTHROPIC_API_KEY": "",
    "REFERENCE_LIBRARY_ROOT": "", "REFERENCE_GITHUB_REPOSITORY": "",
    "REFERENCE_GITHUB_REF": "",
}
SYSTEM_ENV = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA",
              "APPDATA", "COMSPEC", "PATHEXT", "NUMBER_OF_PROCESSORS",
              "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "LANG", "LC_ALL"}


class PortableError(ValueError):
    """An actionable packaging or local configuration error (never key values)."""


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + secrets.token_hex(6) + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def manifest_files(root: Path) -> tuple[list[dict], str]:
    raw = (root / "program_manifest.json").read_bytes()
    manifest = json.loads(raw)
    if (not isinstance(manifest, dict) or manifest.get("schema_version") not in (1, "1.0")
            or not isinstance(manifest.get("files"), list)):
        raise PortableError("程序清单格式无效；请重新解压原始发行 ZIP。")
    rows, seen = [], set()
    for row in manifest["files"]:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            raise PortableError("程序清单包含无效条目。")
        name = row["path"]
        relative = PurePosixPath(name)
        if (not name or name == "." or relative.as_posix() != name or relative.is_absolute() or ".." in relative.parts or "\\" in name
                or ":" in name or any(ord(c) < 32 for c in name)
                or any(part.startswith(".") and part != ".agents" for part in relative.parts)
                or any(part.endswith((".", " ")) for part in relative.parts)
                or any(part.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3",
                    "COM4", "COM5", "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2", "LPT3", "LPT4",
                    "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"} for part in relative.parts)
                or name.casefold() in seen):
            raise PortableError("程序清单路径越界、隐藏或重复。")
        if (not isinstance(row.get("size"), int) or isinstance(row["size"], bool)
                or row["size"] < 0 or not isinstance(row.get("sha256"), str)
                or len(row["sha256"]) != 64
                or any(c not in "0123456789abcdef" for c in row["sha256"])):
            raise PortableError("程序清单长度或 SHA256 无效。")
        seen.add(name.casefold())
        rows.append(row)
    if not rows or "server.py" not in {row["path"] for row in rows}:
        raise PortableError("程序清单缺少原始 API 服务。")
    return rows, hashlib.sha256(raw).hexdigest()


def _verified_file(base: Path, row: dict) -> Path:
    relative = PurePosixPath(row["path"])
    target = base.joinpath(*relative.parts)
    if _is_link(target) or any(_is_link(parent) for parent in target.parents if parent != base.parent):
        raise PortableError("程序路径不能使用符号链接或目录联接。")
    if not target.resolve().is_relative_to(base.resolve()):
        raise PortableError("程序文件路径越界。")
    if not target.is_file() or target.stat().st_size != row["size"]:
        raise PortableError("程序文件缺失或大小变化：" + row["path"])
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != row["sha256"]:
        raise PortableError("程序文件校验失败：" + row["path"])
    return target


def _is_link(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def _reject_data_links(root: Path, destination: Path) -> None:
    if not destination.absolute().is_relative_to(root.absolute()):
        raise PortableError("用户数据目录越界。")
    for part in (destination, *destination.parents):
        if part == root:
            break
        if _is_link(part):
            raise PortableError("用户数据目录不能使用符号链接或目录联接。")


def prepare_workspace(root: Path) -> tuple[Path, str]:
    rows, digest = manifest_files(root)
    program = root / "program"
    workspace = root / "data" / "workspace" / digest
    _reject_data_links(root, workspace)
    for row in rows:
        _verified_file(program, row)
    workspace.mkdir(parents=True, exist_ok=True)
    for row in rows:
        destination = workspace.joinpath(*PurePosixPath(row["path"]).parts)
        if destination.exists():
            _verified_file(workspace, row)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(program.joinpath(*PurePosixPath(row["path"]).parts), destination)
        _verified_file(workspace, row)
    # The original config loads .env automatically. Configuration belongs only
    # in data/settings.json; importing a copied or stray .env is never allowed.
    if list(workspace.glob(".env*")):
        raise PortableError("运行区存在 .env 文件；请移走它并只使用独立模型配置。")
    library = root / "data" / "user-library"
    _reject_data_links(root, library)
    library.mkdir(parents=True, exist_ok=True)
    catalog = library / "catalog.json"
    if not catalog.exists():
        atomic_json(catalog, {"schema_version": 1, "catalog_version": "portable-empty-user-library/v1",
                              "sources": [], "files": [], "topics": [], "unclosed_items": []})
    return workspace, digest


def load_settings(root: Path) -> dict:
    path = root / "data" / "settings.json"
    _reject_data_links(root, path)
    if not path.exists():
        return dict(SETTINGS_TEMPLATE)
    if path.stat().st_size > 65536:
        raise PortableError("模型配置文件过大。")
    values = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(values, dict) or set(values) - set(SETTINGS_TEMPLATE):
        raise PortableError("模型配置包含未允许字段；请按空白模板配置。")
    settings = dict(SETTINGS_TEMPLATE)
    settings.update(values)
    if type(settings["schema_version"]) is not int or settings["schema_version"] != 1:
        raise PortableError("模型配置版本不支持。")
    for key in ("ENABLE_LLM", "ENABLE_TRANSLATION"):
        if not isinstance(settings[key], bool):
            raise PortableError(key + " 必须使用 true 或 false。")
    if settings["LLM_PROVIDER"] not in ("openai", "minimax", "anthropic"):
        raise PortableError("模型提供方必须为 openai、minimax 或 anthropic。")
    for key, value in settings.items():
        if key in ("schema_version", "ENABLE_LLM", "ENABLE_TRANSLATION"):
            continue
        if not isinstance(value, str) or len(value) > 16384 or any(ord(c) < 32 for c in value):
            raise PortableError("模型配置字段类型或内容无效：" + key)
        if key.endswith("BASE_URL") and value:
            from urllib.parse import urlsplit
            url = urlsplit(value)
            if (url.scheme != "https" or not url.hostname or url.username or url.password
                    or url.query or url.fragment):
                raise PortableError("模型服务地址必须为无账号、查询参数的 HTTPS URL：" + key)
    if settings["ENABLE_TRANSLATION"] and not settings["ENABLE_LLM"]:
        raise PortableError("开启模型翻译前请显式开启 ENABLE_LLM。")
    if settings["ENABLE_LLM"]:
        prefix = settings["LLM_PROVIDER"].upper()
        if not settings[prefix + "_API_KEY"].strip() or not settings[prefix + "_MODEL"].strip():
            raise PortableError("已开启模型，但所选提供方的 API_KEY 或 MODEL 仍为空。")
    _validate_library_settings(settings)
    return settings


def _validate_library_settings(settings: dict) -> None:
    """Bind an explicitly selected existing catalogue; never import or rebuild it."""
    library_name = settings["REFERENCE_LIBRARY_ROOT"]
    if library_name:
        library = Path(library_name)
        if not library.is_absolute() or not library.is_dir():
            raise PortableError("指导原则库必须为已存在的绝对目录。")
        if any(_is_link(part) for part in (library, *library.parents)):
            raise PortableError("指导原则库目录不能使用符号链接或目录联接。")
        catalog = library / "catalog.json"
        if _is_link(catalog) or not catalog.is_file() or catalog.stat().st_size > 32 * 1024 * 1024:
            raise PortableError("指导原则库缺少有效 catalog.json。")
        try:
            content = json.loads(catalog.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise PortableError("指导原则库目录文件无法读取。") from exc
        if (not isinstance(content, dict) or content.get("schema_version") != 1
                or not isinstance(content.get("catalog_version"), str)
                or any(not isinstance(content.get(key), list) for key in ("files", "sources", "topics", "unclosed_items"))):
            raise PortableError("指导原则库目录文件格式无效。")
        string_fields = ("file_id", "source_id", "title", "source_title", "file_version", "file_status",
                         "asset_path", "sha256", "language", "publishing_jurisdiction", "kind", "format",
                         "original_filename", "source_url")
        required = (*string_fields, "keywords", "topics", "topic_ids", "is_default", "bytes")
        if (any(not isinstance(row, dict) or any(key not in row for key in required)
                or any(not isinstance(row[key], str) for key in string_fields)
                or any(not isinstance(row[key], list) or any(not isinstance(v, str) for v in row[key])
                       for key in ("keywords", "topics", "topic_ids"))
                or type(row["is_default"]) is not bool or type(row["bytes"]) is not int or row["bytes"] < 0
                or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
                for row in content["files"])
                or any(not isinstance(row, dict) or not isinstance(row.get("id"), str) for row in content["sources"])):
            raise PortableError("指导原则库目录记录格式无效。")
        ids = [row["file_id"] for row in content["files"]]
        source_ids = {row["id"] for row in content["sources"]}
        if len(set(ids)) != len(ids) or any(row["source_id"] not in source_ids for row in content["files"]):
            raise PortableError("指导原则库文件ID重复或来源登记缺失。")
    repository, ref = settings["REFERENCE_GITHUB_REPOSITORY"], settings["REFERENCE_GITHUB_REF"]
    if repository or ref:
        if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", repository)
                or not re.fullmatch(r"[0-9a-fA-F]{40}", ref)):
            raise PortableError("GitHub原件需设置 owner/repo 和40位固定提交；不要填写密钥或下载地址。")


def child_environment(root: Path, settings: dict) -> dict[str, str]:
    # Whitelist OS essentials, not application environment inherited from the
    # user's current working pipeline. No API keys, .env, PYTHONPATH or proxy
    # credentials are inherited. A local user must explicitly configure keys.
    env = {key: value for key, value in os.environ.items() if key.upper() in SYSTEM_ENV}
    system = Path(env.get("SystemRoot", env.get("SYSTEMROOT", "C:/Windows")))
    env["PATH"] = os.pathsep.join((str(root / "runtime"), str(system / "System32"), str(system)))
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1",
                "ENVIRONMENT": "development", "DEBUG_MODE": "false", "LOG_LEVEL": "INFO",
                "HOST": "127.0.0.1", "FORCE_HTTPS": "false", "AUTH_ENABLED": "false",
                "ALERT_ENABLED": "false", "ALERT_EMAIL_ENABLED": "false",
                "ALERT_WEBHOOK_ENABLED": "false", "ALERT_SLACK_ENABLED": "false",
                "ALERT_DINGTALK_ENABLED": "false", "REDIS_URL": "", "MINERU_API_KEY": "",
                "MATRIX_REFERENCE_ROOT": str(root / "data" / "user-library"),
                "MATRIX_REFERENCE_INDEX": str(root / "data" / "user-library" / "index.sqlite"),
                "MATRIX_PORTABLE": "1", "PLAYWRIGHT_BROWSERS_PATH": str(root / "browsers")})
    env.update({"MATRIX_PORTABLE_MODE": "1", "MATRIX_BROWSER_CHANNEL": "chromium"})
    for key, value in settings.items():
        if key == "schema_version" or key.startswith("REFERENCE_"):
            continue
        # Keys remain unavailable to code even if saved while disabled.
        if key.endswith("API_KEY") and (not settings["ENABLE_LLM"]
                or key != settings["LLM_PROVIDER"].upper() + "_API_KEY"):
            value = ""
        env[key] = str(value).lower() if isinstance(value, bool) else value
    if settings["REFERENCE_LIBRARY_ROOT"]:
        env["MATRIX_REFERENCE_ROOT"] = str(Path(settings["REFERENCE_LIBRARY_ROOT"]).resolve())
    if settings["REFERENCE_GITHUB_REPOSITORY"]:
        env["MATRIX_REFERENCE_GITHUB_REPOSITORY"] = settings["REFERENCE_GITHUB_REPOSITORY"]
        env["MATRIX_REFERENCE_GITHUB_REF"] = settings["REFERENCE_GITHUB_REF"].lower()
    return env


def read_state(root: Path) -> dict | None:
    try:
        _reject_data_links(root, root / "data" / "state.json")
        state = json.loads((root / "data" / "state.json").read_text(encoding="utf-8"))
        if (state.get("schema") == SCHEMA and type(state.get("port")) is int
                and 1 <= state["port"] <= 65535 and isinstance(state.get("instance_id"), str)
                and isinstance(state.get("control_token"), str) and type(state.get("pid")) is int
                and state["pid"] > 0):
            return state
    except (OSError, ValueError, TypeError):
        pass
    return None


class _NoControlRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def request_control(state: dict, action: str = "status", timeout: float = 1.0) -> dict | None:
    if action not in ("status", "stop"):
        raise PortableError("无效控制动作。")
    payload = json.dumps({"instance_id": state["instance_id"], "control_token": state["control_token"],
                          "pid": state["pid"], "action": action}).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{state['port']}/portable/control", payload,
                                     {"Content-Type": "application/json"}, method="POST")
    try:
        # Loopback must never be redirected through a user's HTTP proxy.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoControlRedirect())
        with opener.open(request, timeout=timeout) as response:
            result = json.loads(response.read(65536))
        if result.get("instance_id") == state["instance_id"] and result.get("pid") == state["pid"]:
            return result
    except (OSError, ValueError, urllib.error.URLError):
        pass
    return None


@contextlib.contextmanager
def launch_lock(root: Path):
    path = root / "data" / "launcher.lock"
    _reject_data_links(root, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0)
        if path.stat().st_size == 0:
            stream.write(b"0")
            stream.flush()
        try:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise PortableError("另一个启动或停止操作正在执行；请稍后重试。") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def start(root: Path, *, port: int = 0, open_browser: bool = True, timeout: float = 90.0) -> dict:
    if not 0 <= port <= 65535:
        raise PortableError("端口必须为 0（随机）或 1–65535。")
    with launch_lock(root):
        previous = read_state(root)
        if previous and request_control(previous):
            state = previous
        else:
            workspace, digest = prepare_workspace(root)
            settings = load_settings(root)
            python = root / "runtime" / "python.exe"
            if not python.is_file():
                raise PortableError("发行包缺少内置 Python；请重新解压完整 ZIP。")
            instance = secrets.token_hex(20)
            log_path = root / "data" / "launcher.log"
            command = [str(python), "-I", "-X", "utf8", "-B", str(root / "portable" / "launcher.py"),
                       "serve", "--root", str(root), "--instance", instance,
                       "--workspace", str(workspace), "--digest", digest, "--port", str(port)]
            options = {"cwd": str(workspace), "env": child_environment(root, settings),
                       "stdin": subprocess.DEVNULL}
            if os.name == "nt":
                options["creationflags"] = subprocess.CREATE_NO_WINDOW
            with log_path.open("ab", buffering=0) as log:
                process = subprocess.Popen(command, stdout=log, stderr=log, **options)
            deadline = time.monotonic() + timeout
            state = None
            while time.monotonic() < deadline:
                candidate = read_state(root)
                if candidate and candidate["instance_id"] == instance and request_control(candidate):
                    state = candidate
                    break
                if process.poll() is not None:
                    raise PortableError("本地服务启动失败；请查看 data/launcher.log 或运行自检。")
                time.sleep(0.2)
            if state is None:
                # A correctly identified process can be asked to stop; never
                # terminate an arbitrary process or another local application.
                candidate = read_state(root)
                if candidate and candidate["instance_id"] == instance:
                    request_control(candidate, "stop")
                raise PortableError("本地服务未在时限内就绪；请查看 data/launcher.log。")
    if open_browser:
        webbrowser.open(f"http://127.0.0.1:{state['port']}/portable/start")
    print(f"Matrix 已启动：http://127.0.0.1:{state['port']}/portable/start")
    print("运行数据只在本解压目录 data/；发给同事请使用原始发行 ZIP。")
    return {key: value for key, value in state.items() if key != "control_token"}


def stop(root: Path) -> bool:
    with launch_lock(root):
        state = read_state(root)
        if not state or not request_control(state):
            print("本目录没有可确认的运行实例；未停止任何其他程序。")
            return False
        if not request_control(state, "stop"):
            raise PortableError("本实例未确认停止请求；未按 PID 终止任何进程。")
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and request_control(state):
            time.sleep(0.2)
        if request_control(state):
            raise PortableError("停止请求已接收，仍在等待本实例完成正在执行的工作；请稍后再检查。")
    print("本目录的 Matrix HTTP 服务已停止；其他程序未受影响。")
    print("正在执行的查询或模型请求不保证被取消；请在任务完成后停止。")
    return True


def self_check(root: Path) -> dict:
    workspace, digest = prepare_workspace(root)
    settings = load_settings(root)
    result = {"status": "passed", "program_manifest_sha256": digest,
              "workspace": str(workspace), "llm_enabled": settings["ENABLE_LLM"],
              "translation_enabled": settings["ENABLE_TRANSLATION"],
              "reference_library": "existing_catalog" if settings["REFERENCE_LIBRARY_ROOT"] else "separate_user_library",
              "github_original_links": bool(settings["REFERENCE_GITHUB_REPOSITORY"]),
              "runtime_present": (root / "runtime" / "python.exe").is_file(),
              "frontend_present": (workspace / "dist" / "index.html").is_file(),
              "scope": "程序文件、配置和目录自检；不代表线上检索或专业/真人验收。"}
    if not result["runtime_present"] or not result["frontend_present"]:
        result["status"] = "failed"
    atomic_json(root / "data" / "self_check.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def serve(root: Path, workspace: Path, digest: str, instance: str, port: int) -> None:
    expected = root / "data" / "workspace" / digest
    if workspace.resolve() != expected.resolve():
        raise PortableError("运行区与本发行包绑定不一致。")
    verified, actual_digest = prepare_workspace(root)
    if actual_digest != digest or verified.resolve() != workspace.resolve():
        raise PortableError("运行区版本已经变化；请重新启动。")
    # Rebuild rather than trust inherited server-specific configuration. The
    # user's explicit settings are read only here, never from an HTTP request.
    settings = load_settings(root)
    fresh_environment = child_environment(root, settings)
    os.environ.clear()
    os.environ.update(fresh_environment)
    os.chdir(workspace)
    sys.path.insert(0, str(root / "runtime" / "site-packages"))
    sys.path.insert(0, str(workspace))
    sys.path.insert(0, str(root))
    import uvicorn
    from portable.application import build_application
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", port))
    listener.listen(128)
    bound_port = listener.getsockname()[1]
    state = {"schema": SCHEMA, "instance_id": instance, "pid": os.getpid(), "port": bound_port,
             "control_token": secrets.token_urlsafe(40), "program_manifest_sha256": digest,
             "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "workspace": str(workspace)}
    application = build_application(root, workspace, state, settings)
    configuration = uvicorn.Config(application, host="127.0.0.1", port=bound_port,
                                   log_level="info", access_log=False, proxy_headers=False,
                                   timeout_graceful_shutdown=10)
    server = uvicorn.Server(configuration)
    application.stop_callback = lambda: setattr(server, "should_exit", True)
    atomic_json(root / "data" / "state.json", state)
    try:
        server.run(sockets=[listener])
    finally:
        listener.close()
        current = read_state(root)
        if current and current["instance_id"] == instance:
            current["stopped_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            atomic_json(root / "data" / "state.json", current)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Matrix Windows 独立本机便携版")
    parser.add_argument("command", choices=("start", "stop", "status", "self-check", "settings", "serve"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--instance", default="")
    parser.add_argument("--digest", default="")
    parser.add_argument("--workspace", type=Path)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.command == "start":
            start(root, port=args.port, open_browser=not args.no_browser)
        elif args.command == "stop":
            stop(root)
        elif args.command == "status":
            state = read_state(root)
            result = request_control(state) if state else None
            print(json.dumps(result or {"status": "not_running"}, ensure_ascii=False, indent=2))
        elif args.command == "self-check":
            return 0 if self_check(root)["status"] == "passed" else 1
        elif args.command == "settings":
            path = root / "data" / "settings.json"
            _reject_data_links(root, path)
            if not path.exists():
                atomic_json(path, SETTINGS_TEMPLATE)
            print("默认关闭模型。只有自行填写密钥并显式开启才会调用所选模型；请勿转发 data/。")
            if os.name == "nt":
                system = Path(os.environ.get("SystemRoot", "C:/Windows"))
                subprocess.Popen([str(system / "System32" / "notepad.exe"), str(path)])
            else:
                print(path)
        elif args.command == "serve":
            if not args.workspace or not args.instance or not args.digest:
                raise PortableError("内部启动参数不完整。")
            serve(root, args.workspace, args.digest, args.instance, args.port)
        return 0
    except (PortableError, OSError, ValueError) as exc:
        # Configuration errors never include the configuration content.
        print("Matrix：" + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
