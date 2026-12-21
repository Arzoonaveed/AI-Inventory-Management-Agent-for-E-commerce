#!/usr/bin/env python3
"""Start InventraAI with one command.

Development (default): FastAPI on :8000 and Vite on :5173; the browser opens
the React dev server, which proxies /api to FastAPI.

Production: builds the React app once and lets FastAPI serve it on :8000, so
there is a single server and a single URL.

Examples:
    python scripts/run_app.py
    python scripts/run_app.py --prod
    python scripts/run_app.py --smoke-test
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend-react"


def _log(message: str) -> None:
    print(f"[run] {message}", flush=True)


def _browser_host(host: str) -> str:
    return "127.0.0.1" if host in ("", "0.0.0.0", "::") else host


def _port_in_use(host: str, port: int) -> bool:
    probe_host = _browser_host(host)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex((probe_host, port)) == 0


def _require_port(host: str, port: int, label: str, flag: str) -> None:
    if _port_in_use(host, port):
        raise SystemExit(
            f"{label} port {port} is already in use. Stop that process or pass {flag} <port>."
        )


def _http_status(url: str, timeout: float = 2.0) -> int:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.status


def _http_ready(url: str, timeout: float = 1.5) -> bool:
    try:
        return 200 <= _http_status(url, timeout) < 400
    except Exception:
        return False


def _assert_http(label: str, url: str) -> None:
    try:
        status = _http_status(url)
    except Exception as exc:
        raise RuntimeError(f"{label} failed: {url} ({exc})") from exc
    if not 200 <= status < 400:
        raise RuntimeError(f"{label} returned HTTP {status}: {url}")
    _log(f"{label} OK (HTTP {status}): {url}")


def _wait_until_ready(targets: dict[str, str], processes: list[subprocess.Popen], timeout: float) -> None:
    pending = dict(targets)
    deadline = time.time() + timeout
    while pending and time.time() < deadline:
        for name, url in list(pending.items()):
            if _http_ready(url):
                _log(f"{name} ready: {url}")
                del pending[name]
        for process in processes:
            if process.poll() is not None:
                raise RuntimeError(f"a server exited early with code {process.returncode}")
        if pending:
            time.sleep(0.5)
    if pending:
        details = ", ".join(f"{name} ({url})" for name, url in pending.items())
        raise RuntimeError(f"timed out after {timeout:.0f}s waiting for: {details}")


def _pump(stream, prefix: str) -> None:
    try:
        for line in iter(stream.readline, ""):
            print(f"{prefix} {line.rstrip()}", flush=True)
    finally:
        stream.close()


def _spawn(command: list[str], cwd: Path, env: dict[str, str] | None, prefix: str) -> subprocess.Popen:
    kwargs: dict = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(
        command,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        **kwargs,
    )
    threading.Thread(target=_pump, args=(process.stdout, prefix), daemon=True).start()
    return process


def _stop(process: subprocess.Popen, name: str) -> None:
    if process.poll() is not None:
        return
    _log(f"stopping {name}...")
    if os.name == "nt":
        try:
            process.send_signal(signal.CTRL_BREAK_EVENT)
        except (OSError, ValueError):
            process.terminate()
        try:
            process.wait(timeout=6)
            return
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=6)
            return
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
    try:
        process.wait(timeout=6)
    except subprocess.TimeoutExpired:
        pass


def _backend_python() -> str:
    venv_python = PROJECT_ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if venv_python.is_file():
        return str(venv_python)
    return sys.executable


def _verify_backend_python(python: str) -> None:
    result = subprocess.run(
        [python, "-c", "import fastapi, uvicorn"],
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"{python} cannot import fastapi/uvicorn. Activate the project venv or install requirements.txt."
        )


def _vite_command(args: list[str]) -> list[str]:
    node = shutil.which("node")
    if not node:
        raise SystemExit("node was not found on PATH. Install Node.js 18+ first.")
    vite = FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"
    if not vite.is_file():
        raise SystemExit("Vite is not installed. Run: cd frontend-react; npm install")
    return [node, str(vite), *args]


def _backend_command(python: str, host: str, port: int, reload: bool) -> list[str]:
    command = [
        python,
        "-m",
        "uvicorn",
        "src.api.main:app",
        "--host",
        host,
        "--port",
        str(port),
    ]
    if reload:
        command.append("--reload")
    return command


def _open_browser(url: str, disabled: bool) -> None:
    if disabled:
        _log(f"open this URL: {url}")
        return
    _log(f"opening {url}")
    webbrowser.open(url)


def _run(args: argparse.Namespace) -> int:
    processes: list[tuple[str, subprocess.Popen]] = []
    python = _backend_python()
    _verify_backend_python(python)
    frontend_host = "127.0.0.1"
    try:
        if args.prod:
            _require_port(args.host, args.backend_port, "backend", "--backend-port")
            if not args.skip_build:
                _log("building the React frontend...")
                subprocess.run(_vite_command(["build"]), cwd=str(FRONTEND_DIR), check=True)
            dist = FRONTEND_DIR / "dist"
            if not (dist / "index.html").is_file():
                raise SystemExit("frontend-react/dist/index.html is missing. Run without --skip-build.")
            env = os.environ.copy()
            env["FRONTEND_DIR"] = "frontend-react/dist"
            processes.append(
                (
                    "backend",
                    _spawn(
                        _backend_command(python, args.host, args.backend_port, False),
                        PROJECT_ROOT,
                        env,
                        "[backend]",
                    ),
                )
            )
            url = f"http://{_browser_host(args.host)}:{args.backend_port}"
            _wait_until_ready(
                {"backend health": f"{url}/api/health", "React app": f"{url}/"},
                [process for _, process in processes],
                args.timeout,
            )
            if args.smoke_test:
                _assert_http("API", f"{url}/api/health")
                _assert_http("React index", f"{url}/")
                _log("SMOKE TEST PASSED (production mode)")
                return 0
        else:
            _require_port(args.host, args.backend_port, "backend", "--backend-port")
            _require_port(frontend_host, args.frontend_port, "frontend", "--frontend-port")
            frontend_env = os.environ.copy()
            frontend_env["VITE_API_TARGET"] = f"http://{_browser_host(args.host)}:{args.backend_port}"
            processes.append(
                (
                    "backend",
                    _spawn(
                        _backend_command(python, args.host, args.backend_port, args.reload),
                        PROJECT_ROOT,
                        None,
                        "[backend]",
                    ),
                )
            )
            processes.append(
                (
                    "frontend",
                    _spawn(
                        _vite_command(
                            [
                                "--host",
                                frontend_host,
                                "--port",
                                str(args.frontend_port),
                                "--strictPort",
                            ]
                        ),
                        FRONTEND_DIR,
                        frontend_env,
                        "[frontend]",
                    ),
                )
            )
            url = f"http://{frontend_host}:{args.frontend_port}"
            _wait_until_ready(
                {
                    "backend health": f"http://{_browser_host(args.host)}:{args.backend_port}/api/health",
                    "React dev server": f"{url}/",
                },
                [process for _, process in processes],
                args.timeout,
            )
            if args.smoke_test:
                _assert_http("API through the Vite proxy", f"{url}/api/health")
                _assert_http("React dev server", f"{url}/")
                _log("SMOKE TEST PASSED (development mode)")
                return 0

        _open_browser(url, args.no_browser)
        _log("both servers are running. Press Ctrl+C to stop them safely.")
        while True:
            time.sleep(1)
            for name, process in processes:
                if process.poll() is not None:
                    _log(f"{name} exited with code {process.returncode}; shutting down.")
                    return 1
    except KeyboardInterrupt:
        _log("interrupted; shutting down.")
        return 0
    except subprocess.CalledProcessError as exc:
        _log(f"command failed with exit code {exc.returncode}.")
        return 1
    except RuntimeError as exc:
        _log(f"error: {exc}")
        return 1
    finally:
        for name, process in reversed(processes):
            _stop(process, name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Start the InventraAI backend and frontend together.")
    parser.add_argument("--prod", action="store_true", help="build React and serve everything from FastAPI on one port")
    parser.add_argument("--backend-port", type=int, default=int(os.getenv("API_PORT", "8000")))
    parser.add_argument("--frontend-port", type=int, default=5173)
    parser.add_argument("--host", default=os.getenv("API_HOST", "127.0.0.1"))
    parser.add_argument("--reload", action="store_true", help="enable uvicorn auto-reload in development")
    parser.add_argument("--skip-build", action="store_true", help="reuse frontend-react/dist in production mode")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--smoke-test", action="store_true", help="start, verify HTTP endpoints, then shut down")
    parser.add_argument("--timeout", type=float, default=90.0, help="seconds to wait for each server")
    return _run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
