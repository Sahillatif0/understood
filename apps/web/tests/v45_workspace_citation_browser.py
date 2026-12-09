"""Offline end-to-end test of a lesson citation in the real workspace UI."""

import argparse
import os
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

FILE = {"id": "fixture-file", "path": "src/list & links.tsx", "language": "tsx"}
VERS = {
    "id": "fixture-revision",
    "commit_sha": "0123456789abcdef0123456789abcdef01234567",
    "branch": "main",
    "published_at": "2026-01-01T00:00:00Z",
}
BASE = f"/api/v1/repositories/fixture-repository/versions/{VERS['id']}"
CODE = "return item.href ? <a href={item.href}>Read more</a> : null;"
CITATION = {
    "id": "link-evidence",
    "path": FILE["path"],
    "start_line": 28,
    "end_line": 28,
    "text": CODE,
}
PROJECT = {
    "status": "grounded",
    "generation_status": "not_requested",
    "evidence": [],
    "limitations": [],
    "fact_layer": {"facts": []},
    "data": {
        "features": [],
        "project": {
            "purpose": None,
            "repository_summary": {
                "file_count": 1,
                "languages": {"tsx": 1},
                "manifests": [],
                "entry_points": [],
            },
            "limitations": [],
        },
        "architecture": {"components": [], "relationships": []},
    },
    "interpretation": {
        "data": {
            "purpose": "",
            "proposals": [
                {
                    "id": "link-rule",
                    "name": "Learn the link rule",
                    "workflow": "",
                    "teaching_subject": "",
                    "evidence_ids": [],
                    "limitation": "Offline fixture",
                }
            ],
            "groups": [{"proposal_id": "link-rule", "behaviors": []}],
        },
    },
}


def verify(url, executable):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable)
        context = browser.new_context(
            viewport={"width": 320, "height": 640}, has_touch=True
        )
        context.add_init_script(
            'localStorage.setItem("understood:entry-intent", "learn");'
        )
        calls = []
        prohibited = []

        def route_request(route):
            req = route.request
            if not req.url.startswith(url + "/"):
                prohibited.append(req.url)
                route.abort()
                return
            p = urlsplit(req.url)
            if not p.path.startswith("/api/v1/"):
                route.continue_()
                return
            calls.append((req.method, p.path, parse_qs(p.query)))
            answer = {
                "/api/v1/repositories": [
                    {
                        "id": "fixture-repository",
                        "name": "Fixture",
                        "source_kind": "local",
                        "source_key": "fixture",
                        "allow_remote_source": False,
                        "latest_version": VERS,
                        "latest_job": None,
                    }
                ],
                "/api/v1/repositories/fixture-repository/versions": [VERS],
                BASE + "/intelligence/project": PROJECT,
                BASE + "/questions/proposals/link-rule": {
                    "mode": "generated",
                    "lesson_status": "generated",
                    "cached": True,
                    "citations": [CITATION],
                    "uncertainties": [],
                    "teaching": [{"kind": "decision", "claim_indices": [0]}],
                    "visual": {
                        "prediction": {
                            "title": "Project links",
                            "question": "Will this row show a link?",
                            "claim": 0,
                            "cases": [
                                {"label": "Project with a URL", "outcome": True},
                                {"label": "Project without a URL", "outcome": False},
                            ],
                        }
                    },
                    "claims": [
                        {
                            "text": "The row has a link when an address is set.",
                            "simple": "A project only gets a link if it has an address.",
                            "citation_ids": [CITATION["id"]],
                        }
                    ],
                },
                BASE + "/file-at": FILE,
                BASE + f"/files/{FILE['id']}": {
                    **FILE,
                    "text": CODE,
                    "start_line": 28,
                    "end_line": 28,
                    "total_lines": 50,
                },
                BASE + "/files": [FILE],
                BASE + "/graph": {"nodes": [], "edges": [], "truncated": False},
            }.get(p.path)
            route.fulfill(
                status=200, json=answer
            ) if answer is not None else route.fulfill(
                status=404, json={"message": "Fixture does not provide this endpoint."}
            )

        context.route("**/*", route_request)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url, wait_until="domcontentloaded")
        expect(page.get_by_role("heading", name="Your engineering briefing")).to_be_visible()

        def fits_phone():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        fits_phone()
        page.get_by_role("navigation", name="Project navigation").get_by_role(
            "button", name="Understand", exact=True
        ).click()
        page.get_by_text("Explore possible features with AI", exact=True).click()
        page.get_by_role("button", name="Teach me how it works").click()
        lesson = page.get_by_role("region", name="Teaching from this answer")
        expect(lesson.get_by_text("A project only gets a link if it has an address.")).to_be_visible()
        expect(page.get_by_text("Saved lesson", exact=True)).to_be_visible()
        practice = lesson.get_by_text("Try a prediction", exact=True)
        exercise = lesson.get_by_role("region", name="Project links")
        expect(exercise).not_to_be_visible()
        fits_phone()
        practice.tap()
        expect(exercise.get_by_text("Will this row show a link?")).to_be_visible()
        expect(exercise.get_by_role("status")).to_have_text("")
        exercise.get_by_role("button", name="Yes", exact=True).tap()
        expect(exercise.get_by_role("status")).to_contain_text("Correct.")
        exercise.get_by_role("button", name="Switch to Project without a URL").tap()
        expect(exercise.get_by_text("Sample 2 of 2", exact=False)).to_be_focused()
        expect(exercise.get_by_role("status")).to_have_text("")
        exercise.get_by_role("button", name="No", exact=True).press("Enter")
        expect(exercise.get_by_role("status")).to_contain_text("Correct.")
        lesson.get_by_label("Answer explanation depth").select_option("technical")
        expect(exercise.get_by_text("Sample 2 of 2", exact=False)).to_be_visible()
        expect(exercise.get_by_role("status")).to_contain_text("Correct.")
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 640})
            fits_phone()
        citation = exercise.get_by_role("button", name=f"{FILE['path']}:28–28", exact=True)
        citation.tap()
        panel = page.locator("#advanced")
        expect(panel).to_have_attribute("open", "")
        expect(
            panel.get_by_role("heading", name=FILE["path"], exact=True)
        ).to_be_visible()
        expect(panel.locator("code")).to_contain_text("Read more")
        fits_phone()
        assert [
            (method, path, params)
            for method, path, params in calls
            if path.endswith(("/file-at", f"/files/{FILE['id']}"))
        ] == [
            ("GET", BASE + "/file-at", {"path": [FILE["path"]]}),
            ("GET", BASE + f"/files/{FILE['id']}", {"start": ["28"]}),
        ]
        assert [path for method, path, _ in calls if method == "POST"] == [
            BASE + "/questions/proposals/link-rule"
        ]
        assert not errors, errors
        assert not prohibited, prohibited
        context.close()
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=13163, type=int)
    parser.add_argument("--chromium")
    args = parser.parse_args()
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
            env=os.environ | {"NEXT_TELEMETRY_DISABLED": "1"},
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(40):
                if server.poll() is not None:
                    break
                try:
                    with urlopen(url + "/", timeout=5) as response:
                        if response.status == 200:
                            break
                except (OSError, URLError):
                    time.sleep(0.25)
            else:
                raise RuntimeError("The Workspace did not become ready.")
            if server.poll() is not None:
                log.seek(0)
                raise RuntimeError(log.read().decode(errors="replace"))
            verify(url, args.chromium)
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=15)
    print(
        "Phone workspace reached a saved lesson, practice, feedback and pinned source without inference."
    )


if __name__ == "__main__":
    main()
