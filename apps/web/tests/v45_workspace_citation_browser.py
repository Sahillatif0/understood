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


def verify(url, executable, output):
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
                "/api/v1/experience/settings": {
                    "source_sharing": False,
                    "chat_model": None,
                    "embedding_model": None,
                },
                "/api/v1/local-repository-access": {
                    "supported": True,
                    "approved_roots": [],
                },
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
                BASE + "/development": {
                    "baseline_id": None,
                    "target_id": VERS["id"],
                    "state": "first_use",
                    "groups": [],
                    "limitations": [],
                    "stale_walkthroughs": [],
                    "generation": {
                        "status": "not_requested",
                        "cache_hit": False,
                        "annotations": {},
                        "limitations": [],
                    },
                },
                BASE + "/learning": {
                    "states": {},
                    "reviews": [],
                    "attempts": [],
                    "recent": [],
                },
                BASE + "/concepts": {"concepts": []},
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
        page.goto(url + "/?atlas=briefing", wait_until="domcontentloaded")
        page.add_style_tag(content="nextjs-portal { display: none !important; }")
        expect(page.get_by_role("heading", name="Your engineering briefing")).to_be_visible()

        def fits_phone():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        nav = page.get_by_role("navigation", name="Project navigation")
        guide = page.locator(".fg-workspace")
        for width in (320, 390, 701, 768, 1280, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            fits_phone()
            for name in ("Today", "Understand", "Changes", "Knowledge"):
                button = nav.get_by_role("button", name=name, exact=True)
                box = button.bounding_box()
                assert box and box["height"] >= 44, (width, name, box)
                assert 0 <= box["x"] and box["x"] + box["width"] <= width + 1
            for target in ("Project", "Search or run a command", "Use dark forest theme"):
                control = page.get_by_label(target, exact=True).bounding_box()
                assert control and control["height"] >= 44, (width, target, control)
                assert 0 <= control["x"] and control["x"] + control["width"] <= width + 1
            if output and width in (390, 1440):
                page.screenshot(path=output / f"today-{width}.png")
        page.get_by_role("button", name="Use dark forest theme").click()
        expect(guide).to_have_attribute("data-theme", "dark")
        for name in ("Changes", "Knowledge", "Today"):
            nav.get_by_role("button", name=name, exact=True).press("Enter")
            expect(nav.get_by_role("button", name=name, exact=True)).to_have_attribute(
                "aria-current", "page"
            )
            fits_phone()
            if output:
                page.screenshot(path=output / f"{name.lower()}-dark-1440.png")
        page.get_by_role("button", name="Use parchment theme").click()
        expect(guide).to_have_attribute("data-theme", "light")
        page.set_viewport_size({"width": 320, "height": 640})
        page.get_by_text("Settings", exact=True).press("Enter")
        expect(page.get_by_label("Default explanation depth")).to_be_visible()
        settings = page.locator(".studio-settings > div").bounding_box()
        assert settings and 0 <= settings["x"] and settings["x"] + settings["width"] <= 320
        page.get_by_text("Settings", exact=True).press("Enter")
        page.get_by_role("button", name="Import project", exact=True).tap()
        expect(page.get_by_role("region", name="Add a project")).to_be_visible()
        expect(page.get_by_label("GitHub URL")).to_be_visible()
        fits_phone()
        if output:
            page.screenshot(path=output / "import-320.png")
            page.set_viewport_size({"width": 1440, "height": 900})
            page.screenshot(path=output / "import-1440.png")
        page.get_by_role("button", name="Close import", exact=True).click()
        page.set_viewport_size({"width": 320, "height": 640})
        nav.get_by_role("button", name="Understand", exact=True).tap()
        expect(nav.get_by_role("button", name="Understand", exact=True)).to_have_attribute(
            "aria-current", "page"
        )
        page.get_by_text("Explore possible features with AI", exact=True).click()
        page.get_by_role("button", name="Teach me how it works").click()
        lesson = page.get_by_role("region", name="Teaching from this answer")
        expect(lesson.get_by_text("A project only gets a link if it has an address.")).to_be_visible()
        expect(page.get_by_text("Saved lesson", exact=True)).to_be_visible()
        architecture = page.get_by_text("Architecture and source", exact=True)
        expect(page.get_by_role("heading", name="Logical architecture")).not_to_be_visible()
        architecture.press("Enter")
        expect(page.get_by_role("heading", name="Logical architecture")).to_be_visible()
        architecture.press("Enter")
        expect(page.get_by_role("heading", name="Logical architecture")).not_to_be_visible()
        excerpts = page.get_by_text("Review all source excerpts (1)", exact=True)
        expect(page.get_by_role("button", name=f"{FILE['path']}:28–28", exact=True)).not_to_be_visible()
        excerpts.press("Enter")
        expect(page.get_by_role("button", name=f"{FILE['path']}:28–28", exact=True)).to_be_visible()
        excerpts.press("Enter")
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
        if output:
            page.screenshot(path=output / "lesson-390.png", full_page=True)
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
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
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
            verify(url, args.chromium, args.output)
        finally:
            if server.poll() is None:
                server.terminate()
                server.wait(timeout=15)
    print(
        "Phone workspace reached a saved lesson, practice, feedback and pinned source without inference."
    )


if __name__ == "__main__":
    main()
