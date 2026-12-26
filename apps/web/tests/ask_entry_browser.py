"""Replay the dashboard to Ask path, including import and indexing, with no live provider."""

import argparse
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, FILE, VERS


def verify(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 844})
    errors, writes = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    repo = {
        "id": "fixture-repository",
        "source_key": "github:sample/links",
        "source_kind": "github",
        "name": "Links",
        "allow_remote_source": False,
        "latest_version": VERS,
    }
    imported = {
        **repo,
        "id": "new",
        "name": "New",
        "source_key": "github:sample/new",
        "latest_version": None,
        "latest_job": {"id": "queued", "status": "queued", "stage": "waiting"},
    }
    repositories = [repo]
    entries = {key: [] for key in ("screen", "api", "worker", "command", "function")}
    entry = {"path": FILE["path"], "line": 28, "label": "Link editor", "id": "edit"}
    sample = {
        **entries,
        "screen": [{**entry, "navigation": {**entry, "roles": []}}],
        "api": [{**entry, "label": "POST /links", "handler_line": 32}],
    }
    fixtures = {
        "/api/v1/experience/settings": {"source_sharing": False},
        "/api/v1/repositories": repositories,
        "/api/v1/repositories/fixture-repository/versions": [VERS],
        "/api/v1/repositories/new/versions": [VERS],
        "/api/v1/local-repository-access": {"supported": False, "approved_roots": []},
        BASE + "/development": {"groups": [], "state": "first_use", "limitations": []},
        BASE + "/learning": {"states": {}, "reviews": [], "attempts": [], "recent": []},
        BASE + "/intelligence/capability-map": {"entries": sample},
        BASE.replace("fixture-repository", "new") + "/intelligence/capability-map": {
            "entries": entries
        },
        BASE.replace("fixture-repository", "new") + "/files": [{**FILE, "path": "src/index.ts"}],
    }

    def replay(route):
        req = route.request
        if not req.url.startswith(url + "/"):
            return route.abort()
        path = urlsplit(req.url).path
        if not path.startswith("/api/"):
            return route.continue_()
        if req.method != "GET":
            writes.append((path, req.post_data_json))
            if path == BASE + "/questions":
                return route.fulfill(json={"answer": "Fixture answer", "citations": []})
            if path == "/api/v1/repositories":
                repositories.append(imported)
                return route.fulfill(json={"repository_id": "new", "job_id": "queued"})
        if path in fixtures:
            return route.fulfill(json=fixtures[path])
        return route.fulfill(status=404, json={"message": "No fixture"})

    page.route("**/*", replay)
    page.goto(url, wait_until="domcontentloaded", timeout=90000)
    expect(page.locator(".dash-board")).to_be_visible(timeout=30000)
    menu = page.get_by_role("button", name="Menu", exact=True)
    if menu.is_visible():
        menu.click()
    page.get_by_role("navigation", name="Project navigation").get_by_role("button", name="Ask", exact=True).click()
    prompt = page.get_by_role("textbox", name="Ask a question about this repository")
    examples = page.get_by_role("group", name="Try a question").get_by_role("button")
    expect(prompt).to_be_in_viewport(timeout=30000)
    expect(examples).to_have_count(2)
    expect(examples.first).to_contain_text("Link editor")
    expect(examples.last).to_contain_text("POST /links")
    assert parse_qs(urlsplit(page.url).query)["atlas"] == ["ask"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    question = examples.last.inner_text()
    examples.last.click()
    expect(prompt).to_have_value(question)
    expect(prompt).to_be_focused()
    assert not writes, writes
    prompt.press("End")
    prompt.press("Shift+Enter")
    expect(prompt).to_have_value(question + "\n")
    assert not writes, writes
    expect(page.get_by_label("Answer source")).to_have_value("free")
    page.get_by_label("Answer source").select_option("local")
    expect(page.get_by_text("No provider requests")).to_be_visible()
    clear = page.get_by_role("button", name="Clear file preference")
    expect(clear).to_be_visible()
    if width == 320:
        prompt.fill(question + " Show the handler.")
        expect(clear).to_have_count(0)
    else:
        clear.click()
        expect(clear).to_have_count(0)
        prompt.fill("")
        examples.last.click()
        expect(clear).to_be_visible()
    prompt.press("Enter")
    expect(page.get_by_text("Fixture answer")).to_be_visible()
    assert writes[0][1]["local_only"] is True
    payload = writes[0][1]
    assert "path_prefix" not in payload
    if width == 320:
        assert payload["question"] == question + " Show the handler."
        assert "preferred_path" not in payload and "preferred_line" not in payload
    else:
        assert payload["question"] == question
        assert payload["preferred_path"] == FILE["path"]
        assert payload["preferred_line"] == 32

    # Existing bookmarks must not get redirected into Ask.
    page.goto(url + "/?tab=Today")
    features = page.get_by_role("tab", name="Features & Flows")
    expect(features).to_have_attribute("aria-selected", "true")
    page.reload()
    expect(features).to_have_attribute("aria-selected", "true")
    page.get_by_role("button", name="Import project", exact=True).click()
    page.get_by_label("GitHub URL").fill("https://github.com/sample/new")
    page.get_by_role("button", name="Import repository", exact=True).click()
    expect(page.get_by_text("Once indexing finishes", exact=False)).to_be_visible()
    expect(prompt).to_have_count(0)
    imported.update(latest_version=VERS, latest_job=None)
    expect(prompt).to_be_visible(timeout=10000)
    expect(examples).to_have_count(2)
    expect(examples.first).to_contain_text("src/index.ts")
    expect(examples.last).to_contain_text("src/index.ts")
    assert parse_qs(urlsplit(page.url).query)["repo"] == ["new"]
    if menu.is_visible():
        menu.click()
    page.get_by_role("navigation", name="Project navigation").get_by_role("button", name="Explore", exact=True).click()
    page.get_by_label("Project", exact=True).select_option(repo["id"])
    expect(prompt).to_be_visible()
    expect(examples.first).to_contain_text("Link editor")
    assert [path for path, _ in writes] == [BASE + "/questions", "/api/v1/repositories"]
    assert not errors, errors
    page.close()


def verify_project_lifecycle(browser, url):
    page = browser.new_page()
    target = "repo-200"
    repositories = [
        {"id": f"repo-{i:03}", "name": f"Project {i}", "source_kind": "github",
         "source_key": f"github:sample/{i}", "latest_version": VERS if i == 200 else None}
        for i in range(201)
    ]
    versions = [VERS] + [{**VERS, "id": f"version-{i:03}"} for i in range(200)]
    deleted = []

    def replay(route):
        request = route.request
        parsed = urlsplit(request.url)
        if not parsed.path.startswith("/api/"):
            return route.continue_()
        if request.method == "DELETE" and parsed.path == f"/api/v1/repositories/{target}":
            deleted.append(repositories.pop()["id"])
            return route.fulfill(status=204)
        if parsed.path in ("/api/v1/repositories", f"/api/v1/repositories/{target}/versions"):
            items = versions if parsed.path.endswith("/versions") else repositories
            cursor = parse_qs(parsed.query).get("after", [None])[0]
            start = 1 + next((i for i, item in enumerate(items) if item["id"] == cursor), -1)
            return route.fulfill(json=items[start:start + 200])
        return route.fulfill(status=404, json={"message": "No fixture"})

    page.route("**/*", replay)
    page.goto(f"{url}/?repo={target}", wait_until="domcontentloaded")
    expect(page.get_by_label("Project", exact=True)).to_have_value(target)
    expect(page.locator('select option[value^="version-"]')).to_have_count(200)
    keys = [f"understood:saved-lessons:{target}", f"understood:behavior-rules:v1:{target}"]
    page.evaluate("keys => keys.forEach(k => localStorage.setItem(k, '[]'))", keys + ["unrelated"])
    page.on("dialog", lambda dialog: dialog.accept())
    page.get_by_text("Settings", exact=True).click()
    page.get_by_role("button", name="Delete project").click()
    expect(page.get_by_label("Project", exact=True)).to_have_value("repo-000")
    assert deleted == [target]
    assert page.evaluate("keys => keys.map(k => localStorage.getItem(k))", keys + ["unrelated"]) == [None, None, "[]"]
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        for width in (320, 1280):
            verify(browser, f"http://127.0.0.1:{args.port}", width)
        verify_project_lifecycle(browser, f"http://127.0.0.1:{args.port}")
        browser.close()
    print("Dashboard entry, grounded drafts, legacy links and indexing passed.")
