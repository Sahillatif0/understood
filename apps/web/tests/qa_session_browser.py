"""Offline checks for revision-pinned saved answers, drafts and keyboard access."""

import argparse
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from v45_workspace_citation_browser import BASE, CITATION, CODE, FILE, VERS

OLD = {**VERS, "id": "older", "commit_sha": "a" * 40}
OTHER_BASE = BASE.rsplit("/", 1)[0] + "/" + OLD["id"]
PATH = "apps/web/features/implementation/snapshots/[id]/performance/provider-code-inspector.tsx"
STORAGE = "understood:saved-lessons:fixture-repository"


def verify(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 844})
    errors, pending, sources = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    repo = {
        "id": "fixture-repository",
        "name": "Fixture",
        "source_kind": "local",
        "source_key": "fixture",
        "allow_remote_source": False,
        "latest_version": VERS,
    }
    fixture = {
        "/api/v1/experience/settings": {"source_sharing": False},
        "/api/v1/repositories": [repo],
        "/api/v1/repositories/fixture-repository/versions": [VERS, OLD],
    }
    for root in (BASE, OTHER_BASE):
        fixture.update(
            {
                root + "/development": {"groups": [], "state": "first_use", "limitations": []},
                root + "/learning": {"states": {}, "reviews": [], "attempts": [], "recent": []},
                root + "/intelligence/capability-map": {
                    "entries": {k: [] for k in ("screen", "api", "worker", "command", "function")}
                },
                root + "/visual-decisions": {"examples": []},
                root + "/file-at": {**FILE, "path": PATH},
                root + "/files/" + FILE["id"]: {
                    **FILE,
                    "path": PATH,
                    "start_line": 28,
                    "end_line": 28,
                    "total_lines": 28,
                    "text": CODE if root == BASE else "return null;",
                },
            }
        )

    def replay(route):
        req = route.request
        if not req.url.startswith(url + "/"):
            return route.abort()
        path = urlsplit(req.url).path
        if not path.startswith("/api/"):
            return route.continue_()
        if path == BASE + "/questions" and req.method == "POST":
            pending.append(route)
            return
        if path == BASE + "/lesson-changes" and req.method == "POST":
            assert req.post_data_json == {
                "original": OLD["id"],
                "spans": [{"path": PATH, "start_line": 28, "end_line": 28}],
            }
            return route.fulfill(json=[{
                "path": PATH, "start_line": 28, "end_line": 28,
                "before": "return null;", "current": CODE, "status": "changed",
            }])
        if path.endswith("/file-at") or "/files/" in path:
            sources.append(path)
        if req.method == "GET" and path in fixture:
            return route.fulfill(json=fixture[path])
        return route.fulfill(status=404, json={"message": "Not in fixture"})

    page.route("**/*", replay)
    page.goto(url + "/?atlas=ask", wait_until="domcontentloaded", timeout=90000)
    atlas = page.get_by_role("tab", name="Ask & Saved Lessons")
    def explore():
        if width < 801:
            page.get_by_role("button", name="Menu", exact=True).click()
        page.get_by_role("navigation", name="Project navigation").get_by_role(
            "button", name="Explore", exact=True
        ).click()

    qa = page.get_by_role("region", name="Ask the codebase and saved lessons")
    tabs = qa.get_by_role("tablist", name="Questions and saved lessons")
    prompt = qa.get_by_role("textbox")
    turns = qa.get_by_role("article")
    citation = qa.get_by_role("button", name=f"{PATH}:28–28", exact=True)
    answer = {"answer": "A URL enables a link.", "citations": [{**CITATION, "path": PATH}]}
    expect(prompt).to_be_visible(timeout=30000)
    prompt.fill("What enables a link?")
    with page.expect_request("**/questions"):
        prompt.press("Enter")
    prompt.fill("My follow-up draft")
    explore()
    atlas.click()
    expect(qa.get_by_role("button", name="Searching source…")).to_be_disabled()
    pending.pop().fulfill(json=answer)
    expect(turns).to_have_count(1)
    expect(prompt).to_have_value("My follow-up draft")
    explore()
    atlas.click()
    expect(prompt).to_have_value("My follow-up draft")
    expect(turns).to_have_count(1)

    def fits():
        expect(citation.get_by_text("Line 28", exact=True)).to_be_visible()
        assert citation.evaluate("""el => {
          const r = el.getBoundingClientRect();
          return r.left >= 0 && r.right <= innerWidth && el.scrollWidth <= el.clientWidth + 1;
        }""")

    fits()
    # Fail a single write. The UI must not claim a save until a retry succeeds.
    page.evaluate(
        """key => {
      const original = Storage.prototype.setItem;
      Storage.prototype.setItem = function(k, v) {
        if (k === key) {
          Storage.prototype.setItem = original;
          throw new DOMException('Full', 'QuotaExceededError');
        }
        return original.call(this, k, v);
      };
    }""",
        STORAGE,
    )
    save = qa.get_by_role("button", name="Save lesson", exact=True)
    save.click()
    expect(qa.get_by_role("alert")).to_contain_text("Could not update")
    expect(tabs.get_by_role("tab", name="Saved Lessons (0)")).to_be_visible()
    save.click()
    ask = tabs.get_by_role("tab", name="Ask (1)")
    saved = tabs.get_by_role("tab", name="Saved Lessons (1)")
    expect(saved).to_be_visible()
    expect(qa.get_by_role("alert")).to_have_count(0)
    ask.press("ArrowRight")
    expect(saved).to_be_focused()
    expect(qa.get_by_role("tabpanel", name="Saved Lessons (1)")).to_be_visible()
    fits()
    saved.press("Home")
    expect(ask).to_be_focused()
    ask.press("End")
    expect(saved).to_be_focused()
    saved.press("ArrowRight")
    expect(ask).to_be_focused()
    ask.press("ArrowLeft")
    expect(saved).to_be_focused()
    saved.press("ArrowLeft")
    expect(ask).to_be_focused()

    # Switch to a different revision. Draft and thread stay isolated.
    page.locator(".fg-worktree summary").click()
    snapshot = page.get_by_label("View snapshot")
    snapshot.select_option(OLD["id"])
    expect(prompt).to_have_value("")
    expect(turns).to_have_count(0)
    saved.click()
    with page.expect_response("**/files/" + FILE["id"] + "?*"):
        citation.click()
    dialog = page.get_by_role(
        "complementary" if width >= 1024 else "dialog",
        name=f"Source code inspector for {PATH}",
    )
    expect(dialog).to_contain_text(VERS["commit_sha"][:10])
    expect(dialog).to_contain_text("Read more")
    expect(dialog.get_by_role("button", name="Open in workspace")).to_have_count(0)
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    dialog.get_by_role("button", name="Close source inspector", exact=True).click()
    expect(citation).to_be_focused()
    assert sources == [BASE + "/file-at", BASE + "/files/" + FILE["id"]], sources
    snapshot.select_option("")
    expect(prompt).to_have_value("My follow-up draft")
    expect(turns).to_have_count(1)

    # A reload drops the unsaved session but preserves the saved answer. Old
    # or unavailable revisions must never be silently rebound to this one.
    page.evaluate(
        """key => {
      const [saved] = JSON.parse(localStorage.getItem(key));
      const legacy = { ...saved, id: 'legacy', versionId: undefined };
      const missing = { ...saved, id: 'missing', versionId: 'deleted' };
      const historical = { ...saved, id: 'historical', versionId: 'older' };
      localStorage.setItem(key, JSON.stringify([saved,legacy,missing,historical]));
    }""",
        STORAGE,
    )
    page.reload(wait_until="domcontentloaded")
    expect(prompt).to_have_value("")
    expect(turns).to_have_count(0)
    tabs.get_by_role("tab", name="Saved Lessons (4)").click()
    expect(citation).to_have_count(2)
    changes = turns.nth(3).locator("details").filter(has_text="Review saved evidence")
    changes.locator("summary").click()
    expect(changes.locator("pre").first).to_contain_text("return null;")
    expect(changes.locator("pre").last).to_contain_text("Read more")
    expect(turns.nth(1)).to_contain_text("Saved before snapshot tracking")
    expect(turns.nth(2)).to_contain_text("Original snapshot unavailable")
    for idx in (1, 2):
        turns.nth(idx).locator("summary").click()
        expect(turns.nth(idx).locator("pre")).to_contain_text("Read more")
    assert len(sources) == 2
    resume = qa.get_by_role("button", name="Continue in Ask")
    expect(resume).to_have_count(1)
    resume.click()
    expect(prompt).to_be_focused()
    expect(turns).to_have_count(1)
    prompt.fill("What if that fails?")
    expect(qa.get_by_text("Including the previous question", exact=False)).to_contain_text(
        "What enables a link?"
    )
    tabs.get_by_role("tab", name="Saved Lessons (4)").click()
    expect(resume).to_be_disabled()
    turns.first.get_by_role("button", name="Remove").click()
    expect(tabs.get_by_role("tab", name="Saved Lessons (3)")).to_be_visible()
    assert not pending and not errors, (pending, errors)
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        for size in (320, 390, 1280):
            verify(browser, f"http://127.0.0.1:{args.port}", size)
        browser.close()
    print("Drafts, keyboard navigation and saved citation integrity passed at 320, 390 and 1280.")
