"""Browser + real API/worker indexing recovery, with fixture Git transport only."""

import argparse
import os
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch
from urllib.parse import urlsplit
from urllib.request import urlopen

import uvicorn
from app.core.database import get_session_factory
from app.ingestion.models import IngestionError, Language, Snapshot, SourceFile
from app.ingestion.worker import INDEX_REVISION, _prepare, run_once
from app.main import app
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

PREFIX = "/api/v1"
REPO = "https://github.com/fixtures/index-recovery"
FIRST, SECOND = "a" * 40, "b" * 40


def snapshot(commit, value):
    source = f"def current_value():\n    return {value}\n"
    return Snapshot(
        "github:fixtures/index-recovery",
        "index-recovery",
        "main",
        commit,
        (
            SourceFile(
                "value.py", Language.PYTHON, source, sha256(source.encode()).hexdigest()
            ),
        ),
    )


def exercise(url, output):
    factory = get_session_factory()
    worker_args = {"prepare_projection": _prepare, "index_revision": INDEX_REVISION}
    with TestClient(app, base_url="http://127.0.0.1") as api:
        assert api.get(PREFIX + "/repositories").json() == [], (
            "Use a new disposable database"
        )
        seed = api.post(PREFIX + "/repositories", json={"url": REPO})
        assert seed.status_code == 202
        repository = f"{PREFIX}/repositories/{seed.json()['repository_id']}"
        with patch(
            "app.ingestion.worker.load_github_snapshot", return_value=snapshot(FIRST, 1)
        ):
            assert run_once(factory, **worker_args)

        def current():
            response = api.get(repository)
            assert response.status_code == 200
            return response.json()["latest_version"]

        def check_source(version, value):
            base = f"{repository}/versions/{version['id']}"
            files = api.get(base + "/files").json()
            assert [file["path"] for file in files] == ["value.py"]
            source = api.get(f"{base}/files/{files[0]['id']}?start=2").json()
            assert source["text"].strip() == f"return {value}"

        first = current()
        assert first["commit_sha"] == FIRST
        check_source(first, 1)

        with sync_playwright() as pw, ThreadPoolExecutor(max_workers=1) as workers:
            browser = pw.chromium.launch()
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_init_script(
                'localStorage.setItem("understood:entry-intent", "learn");'
            )
            prohibited = []

            def route_request(route):
                req = route.request
                p = urlsplit(req.url)
                if not req.url.startswith(url + "/"):
                    prohibited.append(req.url)
                    return route.abort()
                if not p.path.startswith(PREFIX + "/"):
                    return route.continue_() if req.method == "GET" else route.abort()
                if req.method != "GET" and (req.method, p.path) != (
                    "POST",
                    repository + "/reindex",
                ):
                    prohibited.append(f"{req.method} {p.path}")
                    return route.abort()
                return route.continue_()

            context.route("**/*", route_request)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(url, wait_until="domcontentloaded")
            status = page.locator(".fg-index-status")
            expect(status).to_contain_text(FIRST[:10])

            for outcome in ("failed", "unchanged", "updated"):
                button = page.get_by_role("button", name="Re-index", exact=True)
                if not button.is_visible():
                    page.get_by_text("Settings", exact=True).click()
                button.click()
                expect(status).to_contain_text("Index queued")
                expect(status).to_contain_text(FIRST[:10])
                reached = Event()
                release = Event()

                def read_fixture(
                    _url,
                    *,
                    branch=None,
                    outcome=outcome,
                    reached=reached,
                    release=release,
                ):
                    reached.set()
                    if not release.wait(30):
                        raise RuntimeError("Fixture worker timed out")
                    if outcome == "failed":
                        raise IngestionError("Controlled source read failure.")
                    return (
                        snapshot(SECOND, 2)
                        if outcome == "updated"
                        else snapshot(FIRST, 1)
                    )

                with patch(
                    "app.ingestion.worker.load_github_snapshot",
                    side_effect=read_fixture,
                ):
                    pending = workers.submit(run_once, factory, **worker_args)
                    try:
                        assert reached.wait(10)
                        expect(status).to_contain_text("fetching")
                        expect(status).to_contain_text(FIRST[:10])
                        assert current()["id"] == first["id"]
                        check_source(first, 1)
                        if outcome == "failed":
                            page.screenshot(
                                path=output / "index-running-old-snapshot.png"
                            )
                    finally:
                        release.set()
                    assert pending.result(timeout=30)

                message = {
                    "failed": "Indexing failed. Controlled source read failure.",
                    "unchanged": "No changes to index.",
                    "updated": "Indexing complete.",
                }[outcome]
                expect(status).to_contain_text(message)
                latest = current()
                if outcome == "updated":
                    assert latest["id"] != first["id"]
                    assert latest["commit_sha"] == SECOND
                    expect(status).to_contain_text(SECOND[:10])
                    check_source(latest, 2)
                else:
                    expect(status).to_contain_text(FIRST[:10])
                    assert latest["id"] == first["id"]
                check_source(first, 1)
                print(f"PASS stage: {outcome}", flush=True)
                page.screenshot(path=output / f"index-{outcome}.png")

            assert not errors and not prohibited, (errors, prohibited)
            context.close()
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=13174)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--api-port", type=int, default=18174)
    args = parser.parse_args()
    assert (
        os.environ["UNDERSTOOD_DATABASE_URL"]
        .rsplit("/", 1)[-1]
        .startswith("understood_dot_browser_")
    ), "Do not run against an application database"
    assert os.environ.get("UNDERSTOOD_ALLOW_SOURCE_SHARING") == "false"
    assert os.environ.get("UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING") == "false"
    args.output.mkdir(parents=True, exist_ok=True)
    web = Path(__file__).resolve().parents[1]
    url = f"http://127.0.0.1:{args.port}"
    expect.set_options(timeout=20_000)
    api_server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=args.api_port, log_level="warning")
    )
    api_thread = Thread(target=api_server.run, daemon=True)
    api_thread.start()
    try:
        for _ in range(100):
            if api_server.started:
                break
            if not api_thread.is_alive():
                raise RuntimeError("The fixture API stopped")
            time.sleep(0.1)
        else:
            raise RuntimeError("The fixture API did not become ready")
        run_browser(web, url, args)
    finally:
        api_server.should_exit = True
        api_thread.join(timeout=10)


def run_browser(web, url, args):
    with tempfile.TemporaryFile() as log:
        server = subprocess.Popen(
            [
                "node",
                "node_modules/next/dist/bin/next",
                "dev",
                "--webpack",
                "--hostname",
                "127.0.0.1",
                "--port",
                str(args.port),
            ],
            cwd=web,
            env=os.environ
            | {
                "NEXT_TELEMETRY_DISABLED": "1",
                "UNDERSTOOD_API_ORIGIN": f"http://127.0.0.1:{args.api_port}",
            },
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(60):
                if server.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(log.read().decode(errors="replace"))
                try:
                    with urlopen(url, timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.5)
            else:
                raise RuntimeError("Workspace did not become ready")
            exercise(url, args.output)
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=15)
    print("PASS: browser observed failure, same-source retry, and new publication.")


if __name__ == "__main__":
    main()
