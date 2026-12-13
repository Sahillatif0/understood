"""Exercise Guide recovery, Atlas captions and change evidence without a provider."""

import argparse
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, CITATION, CODE, FILE, PROJECT, VERS


def check_text(locator, min_size=12):
    expect(locator).to_be_visible()
    metrics = locator.evaluate("""el => {
        const css = getComputedStyle(el), rect = el.getBoundingClientRect();
        return [parseFloat(css.fontSize), el.scrollWidth - el.clientWidth,
                rect.left, innerWidth - rect.right];
    }""")
    size, overflow, left, right = metrics
    assert size >= min_size and overflow <= 1 and min(left, right) >= -1, metrics


def contrast(text, surface):
    def luminance(color):
        rgb = [int(n) / 255 for n in re.findall(r"\d+", color)]
        linear = [
            v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb
        ]
        return sum(x * y for x, y in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))

    fg = luminance(text.evaluate("el => getComputedStyle(el).color"))
    bg = luminance(surface.evaluate("el => getComputedStyle(el).backgroundColor"))
    return (max(fg, bg) + 0.05) / (min(fg, bg) + 0.05)


def verify(browser, url, width, captures=None):
    page = browser.new_page(
        viewport={"width": width, "height": 844}, reduced_motion="reduce"
    )
    errors = []
    reads = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    old = {**VERS, "id": "earlier", "commit_sha": "d" * 40}
    path = FILE["path"]
    repository = {
        "id": "fixture-repository",
        "name": "Links",
        "source_kind": "local",
        "source_key": "fixture",
        "latest_version": VERS,
        "allow_remote_source": False,
    }
    source = {**CITATION, "content": CODE, "version_id": VERS["id"], "side": "after"}
    change = {
        "id": "g",
        "kind": "modified",
        "title": "Show a link",
        "paths": {path: "modified"},
        "symbols": {},
        "routes": {},
        "dependency_changes": 0,
        "capabilities": [],
        "concepts": [],
        "diffs": {},
        "evidence": [source],
        "limitations": [],
    }
    field = "full_label_for_a_very_long_link_address"
    param = "an_unusually_long_declared_parameter"
    entry = {"id": "link", "label": "Link editor", "path": path, "line": 28}
    screen = {
        **entry,
        "kind": "screen",
        "component": "Editor",
        "roles": [],
        "route": "/edit",
    }
    editor = {
        **screen,
        "id": "new",
        "label": "New article",
        "route": "/new",
        "line": 40,
    }
    entries = {
        "screen": [{**entry, "navigation": screen}, {**editor, "navigation": editor}],
        "api": [{**entry, "label": f"POST /links/{{{param}}}", "handler_line": 31}],
        "worker": [{**entry, "label": "save_async", "inputs": [param]}],
        "command": [{**entry, "label": "save", "inputs": [param]}],
        "function": [{**entry, "label": "createLink", "inputs": [param]}],
    }
    fixtures = {
        "/api/v1/experience/settings": {"source_sharing": False},
        "/api/v1/repositories": [repository],
        "/api/v1/repositories/fixture-repository/versions": [VERS, old],
        BASE + "/intelligence/capability-map": {
            "entries": entries,
            "coverage_partial": False,
        },
        BASE + "/intelligence/screen-walkthrough": {
            "walkthrough": {
                **entry,
                "fields": [{"label": field}],
                "actions": [
                    {"label": "Save link", "outcomes": [{"label": "Return to list"}]}
                ],
            }
        },
        BASE + "/intelligence/areas": {"areas": [], "truncated": False},
        BASE + "/learning": {"states": {}, "reviews": [], "attempts": [], "recent": []},
        BASE + "/concepts": {"concepts": []},
        BASE + "/development": {
            "state": "changes",
            "baseline_id": old["id"],
            "target_id": VERS["id"],
            "groups": [change],
            "limitations": [],
            "stale_walkthroughs": [],
        },
    }

    def replay(route):
        req = route.request
        if not req.url.startswith(url + "/"):
            return route.abort()
        target = urlsplit(req.url)
        if not target.path.startswith("/api/"):
            return route.continue_()
        if req.method != "GET":
            errors.append(f"Unexpected {req.method}: {target.path}")
            return route.abort()
        if target.path.endswith("/screen-walkthrough") and parse_qs(target.query)[
            "line"
        ] == ["40"]:
            return route.fulfill(
                json={
                    "walkthrough": {
                        **editor,
                        "fields": [],
                        "actions": [
                            {
                                "label": "Publish article",
                                "outcomes": [
                                    {"label": "Redirect", "detail": "/article/slug"}
                                ],
                            }
                        ],
                    }
                }
            )
        if target.path == BASE + "/intelligence/project":
            reads.append(parse_qs(target.query))
            if len(reads) == 1:
                return route.fulfill(
                    status=503, json={"message": "Index temporarily unavailable."}
                )
            return route.fulfill(json=PROJECT)
        if target.path in fixtures:
            return route.fulfill(json=fixtures[target.path])
        return route.fulfill(status=404, json={"message": "No fixture"})

    page.route("**/*", replay)
    page.goto(url + "/?tab=Today", wait_until="domcontentloaded", timeout=90000)
    masthead = page.locator(".workbench-masthead")
    expect(masthead).to_contain_text("Indexed revision")
    expect(masthead.locator("code")).to_have_text(VERS["commit_sha"][:10])
    header = page.locator(".fg-header")
    controls = header.locator("button:visible, select:visible, summary:visible")
    assert all(
        min(bound["x"], width - (bound["x"] + bound["width"])) >= -1
        for item in controls.all()
        if (bound := item.bounding_box()) is not None
    )
    if width <= 800:
        assert header.bounding_box()["height"] <= 128
    expect(page.get_by_role("tablist", name="Repository atlas views")).to_be_visible()
    preview = page.get_by_label("Selected feature preview")
    steps = preview.locator(".atlas-screen-steps li")
    expect(steps).to_have_text(
        [re.compile(field), re.compile("Save link"), re.compile("Return to list")]
    )
    for step in steps.all():
        check_text(step, 14)
    if captures:
        captures.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=captures / f"workbench-{width}.png")
    page.get_by_role("button", name="New article", exact=True).click()
    captions = preview.locator(".atlas-publishing__caption")
    expect(captions).to_have_text(
        [
            re.compile("Write a draft"),
            re.compile("Publish article"),
            re.compile("response points"),
        ]
    )
    for caption in captions.all():
        check_text(caption)
    for name in ("API endpoints", "Background tasks", "Commands", "Callable functions"):
        page.get_by_role("button", name=name, exact=True).click()
        choice = page.locator('.atlas-feature-choice[aria-pressed="true"]')
        check_text(choice)
        for part in choice.locator("span").all():
            check_text(part)
        caption = preview.locator("figcaption")
        expect(caption).to_contain_text(
            f"{path}:{31 if name == 'API endpoints' else 28}"
        )
        expect(caption).to_contain_text(param)
        check_text(caption)
        for label in caption.locator("strong, code, span").all():
            check_text(label)
        assert preview.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    page.get_by_role("button", name="Open Code Guide", exact=True).click()
    expect(page.get_by_role("main").get_by_role("alert")).to_contain_text(
        "Index temporarily unavailable."
    )
    page.get_by_role("button", name="Retry Code Guide").press("Enter")
    expect(
        page.get_by_role("heading", name="Project overview", exact=True)
    ).to_be_visible()
    assert reads == [{"batch": ["0"]}, {"batch": ["0"]}], reads

    changes = page.get_by_label("Project navigation").get_by_role(
        "button", name="Changes"
    )
    if not changes.is_visible():
        page.get_by_role("button", name="Menu", exact=True).click()
    changes.click()
    rail = page.get_by_label("Change evidence")
    status = rail.get_by_text("modified", exact=True)
    link = page.locator(".fg-code-note .fg-source-link")
    check_text(status)
    check_text(link)
    assert contrast(status, rail) >= 4.5
    assert contrast(link, page.locator(".fg-workspace")) >= 4.5
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--chromium")
    parser.add_argument("--capture-dir", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=args.chromium)
        for viewport in (320, 390, 1280):
            verify(
                chromium, f"http://127.0.0.1:{args.port}", viewport, args.capture_dir
            )
        chromium.close()
    print(
        "Guide retry, Atlas captions and change evidence passed on phone and desktop."
    )
