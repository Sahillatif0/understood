"""Replay a saved lesson and indexed source in the actual Workspace, with no provider."""

import argparse
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import PROJECT


def verify(url, record, output):
    version, file, saved = (record[key] for key in ("version", "file", "lesson"))
    lesson_path = (
        f"/api/v1/repositories/{version['repository_id']}/versions/{version['id']}"
    )
    assert saved["mode"] == saved["lesson_status"] == "generated"
    citation = next(
        c
        for c in saved["citations"]
        if c["path"] == file["path"] and c["start_line"] > 1
    )
    line = citation["start_line"]
    lines = file["text"].splitlines()
    assert lines[line - 1].strip()
    relevant = [
        item.strip() for item in lines[line - 1 : citation["end_line"]] if item.strip()
    ]
    assert any("href" in item for item in relevant)
    assert any("href" in item for item in citation["text"].splitlines())
    expected_label = f"{file['path']}:{line}\u2013{citation['end_line']}"
    short_label = f"Source: {Path(file['path']).name}, line {line}"
    proposal = PROJECT["interpretation"]["data"]["proposals"][0]["id"]
    teach_path = f"{lesson_path}/questions/proposals/{proposal}"
    metadata = {key: file[key] for key in ("id", "path", "language")}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width in (320, 390):
            context = browser.new_context(
                viewport={"width": width, "height": 844}, has_touch=True
            )
            context.add_init_script(
                'localStorage.setItem("understood:entry-intent", "learn");'
            )
            calls, external = [], []

            def route_request(route, *, calls=calls, external=external):
                req = route.request
                p = urlsplit(req.url)
                if not req.url.startswith(url + "/"):
                    external.append(req.url)
                    return route.abort()
                if not p.path.startswith("/api/v1/"):
                    return route.continue_() if req.method == "GET" else route.abort()
                calls.append((req.method, p.path, parse_qs(p.query)))
                if req.method != "GET" and (req.method, p.path) != ("POST", teach_path):
                    raise AssertionError(f"unexpected write: {req.method} {p.path}")
                endpoints = {
                    "/api/v1/repositories": [
                        {
                            "id": version["repository_id"],
                            "name": "MyPortfolio",
                            "source_kind": "local",
                            "source_key": "replay",
                            "allow_remote_source": False,
                            "latest_version": version,
                            "latest_job": None,
                        }
                    ],
                    f"/api/v1/repositories/{version['repository_id']}/versions": [
                        version
                    ],
                    lesson_path + "/intelligence/project": PROJECT,
                    teach_path: {**saved, "cached": True},
                    lesson_path + "/file-at": metadata,
                    lesson_path + "/files": [metadata],
                    lesson_path + "/graph": {
                        "nodes": [],
                        "edges": [],
                        "truncated": False,
                    },
                }
                if p.path == f"{lesson_path}/files/{file['id']}":
                    start = int(parse_qs(p.query).get("start", ["1"])[0])
                    end = min(len(lines), start + 79)
                    endpoints[p.path] = {
                        **metadata,
                        "text": "\n".join(lines[start - 1 : end]),
                        "start_line": start,
                        "end_line": end,
                        "total_lines": len(lines),
                    }
                return (
                    route.fulfill(status=200, json=endpoints[p.path])
                    if p.path in endpoints
                    else route.fulfill(status=404, json={"message": "Not recorded."})
                )

            context.route("**/*", route_request)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
            page.goto(url, wait_until="networkidle")
            expect(
                page.get_by_role("navigation", name="Project navigation")
            ).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_role("navigation", name="Project navigation").get_by_role(
                "button", name="Understand", exact=True
            ).tap()
            overview = page.get_by_role("region", name="Learn this project")
            journey_depth = overview.get_by_label("Journey explanation depth")
            for value in ("detailed", "technical", "simple"):
                journey_depth.select_option(value)
                expect(
                    overview.get_by_role("button", name="Meet the project")
                ).to_be_visible()
            page.get_by_text("Explore possible features with AI", exact=True).tap()
            page.get_by_role("button", name="Teach me how it works").tap()
            lesson = page.get_by_role("region", name="Teaching from this answer")
            depth = lesson.get_by_label("Answer explanation depth")
            expect(lesson).to_be_visible()
            steps = lesson.get_by_role("navigation", name="Lesson steps").first
            steps.get_by_role("button", name="Next step").tap()
            for value in ("detailed", "technical", "simple"):
                depth.select_option(value)
                expect(steps).to_contain_text("Step 2 of 3")
            steps.get_by_role("button", name="Previous step").tap()
            visible_source = lesson.get_by_role("button", name=short_label, exact=True)
            for _ in range(len(saved["claims"])):
                if visible_source.first.is_visible():
                    break
                lesson.get_by_role("button", name="Next step").tap()
            expect(visible_source.first).to_be_visible()
            assert visible_source.first.bounding_box()["height"] >= 44
            depth.select_option("detailed")
            depth.select_option("technical")
            exact_source = lesson.get_by_role(
                "button", name=expected_label, exact=True
            ).first
            expect(exact_source).to_be_visible()
            depth.select_option("simple")
            expect(visible_source.first).to_be_visible()
            if width == 320:
                visible_source.first.tap()
            else:
                depth.select_option("technical")
                exact_source.press("Enter")
            panel = page.locator("#advanced")
            expect(panel).to_have_attribute("open", "")
            expect(
                panel.get_by_role("heading", name=file["path"], exact=True)
            ).to_be_visible()
            code = panel.get_by_label(
                f"Source code, starting at line {line}", exact=True
            )
            expect(code).to_contain_text("href")
            expect(code).to_be_focused()
            bounds = code.bounding_box()
            assert bounds and 0 <= bounds["y"] < 300, bounds
            assert ("GET", lesson_path + "/file-at", {"path": [file["path"]]}) in calls
            assert (
                "GET",
                f"{lesson_path}/files/{file['id']}",
                {"start": [str(line)]},
            ) in calls
            assert [path for method, path, _ in calls if method == "POST"] == [
                teach_path
            ]
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors and not external, (errors, external)
            page.screenshot(path=output / f"myportfolio-citation-{width}.png")
            print(
                f"PASS {width}px {version['commit_sha']} {file['path']}:{line}",
                flush=True,
            )
            context.close()
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--port", type=int, default=13172)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    record = json.loads(args.record.read_text("utf-8-sig"))
    web = Path(__file__).resolve().parents[1]
    url = f"http://127.0.0.1:{args.port}"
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
                "UNDERSTOOD_API_ORIGIN": "http://127.0.0.1:1",
            },
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(60):
                if server.poll() is not None:
                    break
                try:
                    with urlopen(url + "/", timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.5)
            else:
                raise RuntimeError("Workspace did not become ready.")
            if server.poll() is not None:
                log.seek(0)
                raise RuntimeError(log.read().decode(errors="replace"))
            verify(url, record, args.output)
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=15)


if __name__ == "__main__":
    main()
