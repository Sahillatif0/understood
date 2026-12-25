"""Build and run a local Understood source release with the standard library."""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from contextlib import suppress
from http.client import HTTPConnection, HTTPException
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API = ROOT / "apps" / "api"
WEB = ROOT / "apps" / "web"
WINDOWS = os.name == "nt"
PYTHON = API / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
NEXT = WEB / "node_modules/next/dist/bin/next"
HOST = "127.0.0.1"
API_PORT, WEB_PORT = 8000, 3000
API_URL = f"http://{HOST}:{API_PORT}"
WEB_URL = f"http://{HOST}:{WEB_PORT}"


class LaunchError(Exception):
    """A launch failure with a user-facing explanation."""


def preflight(external_db: bool, skip_build: bool) -> dict[str, str]:
    if external_db and not os.environ.get("UNDERSTOOD_DATABASE_URL", "").strip():
        raise LaunchError("Set UNDERSTOOD_DATABASE_URL in your shell before using --external-db.")
    if skip_build:
        for path in (PYTHON, NEXT, WEB / ".next/BUILD_ID"):
            if not path.is_file():
                raise LaunchError(
                    f"Missing {path.relative_to(ROOT)}. Run again without --skip-build."
                )

    required = ["node"]
    if not skip_build:
        required.extend(["uv", "npm"])
    if not external_db:
        required.append("docker")
    tools = {}
    for name in required:
        path = shutil.which("npm.cmd" if WINDOWS and name == "npm" else name)
        if not path:
            raise LaunchError(f"Install {name} and make sure it is on PATH.")
        tools[name] = path
    version = subprocess.run(
        [tools["node"], "--version"], capture_output=True, text=True, timeout=10
    )
    major = version.stdout.strip().lstrip("v").split(".")[0]
    if version.returncode or not major.isdigit() or int(major) < 22:
        raise LaunchError("Install Node.js 22 or newer and make sure it is on PATH.")

    for port in (API_PORT, WEB_PORT):
        with socket.socket() as probe:
            if not WINDOWS:
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((HOST, port))
            except OSError as exc:
                raise LaunchError(
                    f"Cannot bind {HOST}:{port}. Free port {port} and retry."
                ) from exc
    return tools


def start(cwd: Path, command: list) -> subprocess.Popen:
    # Give each command its own process group, including build tools and their children.
    group = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if WINDOWS
        else {"start_new_session": True}
    )
    env = os.environ.copy()
    if cwd == WEB:
        env.update(NEXT_TELEMETRY_DISABLED="1", UNDERSTOOD_API_ORIGIN=API_URL)
    elif cwd == API:
        env["UV_PROJECT_ENVIRONMENT"] = str(API / ".venv")
    return subprocess.Popen(command, cwd=cwd, env=env, **group)


def stop(children: list[subprocess.Popen]) -> None:
    for child in children:
        with suppress(ProcessLookupError):
            if WINDOWS:
                if child.poll() is None:
                    with suppress(OSError):
                        child.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                os.killpg(child.pid, signal.SIGTERM)

    deadline = time.monotonic() + 5
    for child in children:
        with suppress(subprocess.TimeoutExpired):
            child.wait(timeout=max(0, deadline - time.monotonic()))
        if WINDOWS:
            if child.poll() is None:
                with suppress(OSError, subprocess.TimeoutExpired):
                    subprocess.run(
                        ["taskkill", "/PID", str(child.pid), "/T", "/F"],
                        capture_output=True,
                        timeout=5,
                    )
        else:
            # The group can outlive its leader.
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGKILL)
        if child.poll() is None:
            child.kill()
            child.wait()


def run_step(label: str, cwd: Path, command: list, hint: str) -> None:
    print(f"Understood | {label}...", flush=True)
    child = start(cwd, command)
    try:
        # Timed waits keep Ctrl+C responsive on Windows.
        while child.poll() is None:
            time.sleep(0.2)
    except KeyboardInterrupt:
        stop([child])
        raise
    if child.returncode:
        stop([child])
        raise LaunchError(f"{label} failed (exit {child.returncode}). {hint}")


def prepare(tools: dict[str, str]) -> None:
    if "docker" in tools:
        run_step(
            "Starting PostgreSQL",
            ROOT,
            [tools["docker"], "compose", "up", "-d", "--wait", "db"],
            "Start Docker, check Compose supports --wait and verify port 5432 is free.",
        )
    if "uv" in tools:
        run_step(
            "Installing API dependencies",
            API,
            [tools["uv"], "sync", "--locked"],
            "Check uv, Python 3.12-3.14 availability and network access.",
        )
        run_step(
            "Installing web dependencies",
            WEB,
            [tools["npm"], "ci"],
            "Check npm registry access and the error above.",
        )
        run_step(
            "Building the web app",
            WEB,
            [tools["npm"], "run", "build"],
            "Check the Next.js build output above.",
        )
    run_step(
        "Migrating PostgreSQL",
        API,
        [PYTHON, "-m", "alembic", "upgrade", "head"],
        "Check UNDERSTOOD_DATABASE_URL, database access and pgvector availability.",
    )


def reachable(port: int, path: str) -> bool:
    # Connect directly to loopback without following redirects or using proxy settings.
    connection = HTTPConnection(HOST, port, timeout=1)
    try:
        connection.request("GET", path)
        with connection.getresponse() as response:
            return response.status == 200
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


def supervise(node: str) -> None:
    services = {
        "API": (
            API,
            [PYTHON, "-m", "uvicorn", "app.main:app", "--host", HOST, "--port", str(API_PORT)],
        ),
        "worker": (API, [PYTHON, "-m", "app.ingestion.worker"]),
        "web": (WEB, [node, NEXT, "start", "--hostname", HOST, "--port", str(WEB_PORT)]),
    }
    children = {}
    try:
        for name, (cwd, command) in services.items():
            print(f"Understood | Starting {name}...", flush=True)
            children[name] = start(cwd, command)
        deadline = time.monotonic() + 90
        ready = False
        while True:
            # A service can exit while either HTTP request is in flight.
            responding = ready or (reachable(API_PORT, "/readyz") and reachable(WEB_PORT, "/"))
            for name, child in children.items():
                code = child.poll()
                if code is not None:
                    raise LaunchError(f"{name} exited (exit {code}). Check its output above.")
            if not ready:
                if responding:
                    print(
                        f"Understood ready at {WEB_URL} (API {API_URL}). Press Ctrl+C to stop.",
                        flush=True,
                    )
                    ready = True
                elif time.monotonic() >= deadline:
                    raise LaunchError(f"Startup timed out. Check {API_URL}/readyz and {WEB_URL}.")
            time.sleep(0.5)
    finally:
        stop(list(children.values()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build and run Understood locally. Ctrl+C stops the app and leaves PostgreSQL running."
    )
    parser.add_argument(
        "--external-db",
        action="store_true",
        help="Skip Docker Compose and migrate the database in UNDERSTOOD_DATABASE_URL.",
    )
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="Reuse installed dependencies and the production web build. Migrations still run.",
    )
    args = parser.parse_args(argv)
    try:
        tools = preflight(args.external_db, args.skip_build)
        prepare(tools)
        supervise(tools["node"])
    except KeyboardInterrupt:
        print("\nUnderstood stopped. PostgreSQL was left running.")
        return 130
    except (LaunchError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"Understood could not run. {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    if WINDOWS:
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    sys.exit(main())
