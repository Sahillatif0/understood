"""Replay the Ask-first path, including import and indexing, with no live provider."""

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
        "api": [{**entry, "label": "POST /links"}],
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
    prompt.fill(question + " Show the handler.")
    prompt.press("Enter")
    expect(page.get_by_text("Fixture answer")).to_be_visible()
    assert writes[0][1]["question"] == question + " Show the handler."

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
    features.click()
    page.get_by_label("Project", exact=True).select_option(repo["id"])
    expect(prompt).to_be_visible()
    expect(examples.first).to_contain_text("Link editor")
    assert [path for path, _ in writes] == [BASE + "/questions", "/api/v1/repositories"]
    assert not errors, errors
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
        browser.close()
    print("Ask-first entry, grounded drafts, legacy links and indexing passed.")
