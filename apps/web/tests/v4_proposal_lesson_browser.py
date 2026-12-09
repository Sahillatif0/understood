"""Exercise persisted discovery and mock teaching through the production UI."""

import json
import os
from hashlib import sha256
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

WEB = os.environ.get("V4_PROPOSAL_WEB", "http://127.0.0.1:13024")
OUT = Path("test-results/v4/real-world/proposal-lessons")
FROZEN = Path("test-results/v4/real-world/integrated-live")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    frozen = sha256((FROZEN / "physical.jsonl").read_bytes()).hexdigest()
    expect.set_options(timeout=25000)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(
            viewport={"width": 1440, "height": 900}, record_video_dir=OUT / "motion"
        )
        page = ctx.new_page()
        calls = []
        page.on("request", lambda request: calls.append(request.url) if request.method == "POST" else None)
        page.goto(WEB, wait_until="networkidle")
        repository = page.request.get(WEB + "/api/v1/repositories").json()[0]
        assert repository["name"] == "MyPortfolio" and not repository["allow_remote_source"]
        version = repository["latest_version"]
        base = f"{WEB}/api/v1/repositories/{repository['id']}/versions/{version['id']}"

        def open_proposals():
            page.get_by_role("navigation", name="Project navigation").get_by_role(
                "button", name="Understand", exact=True
            ).click()
            summary = page.get_by_text("Explore possible features with AI", exact=True)
            if not summary.evaluate("(el) => el.parentElement.open"):
                summary.click()

        def lesson_for(name):
            return page.locator("section.fg-journey").filter(
                has=page.get_by_role("heading", name=name, exact=True)
            ).first

        def submit(feature):
            button = lesson_for(feature).get_by_role("button", name="Teach me how it works")
            button.focus()
            with page.expect_response(lambda response: "/questions/proposals/" in response.url) as call:
                page.keyboard.press("Enter")
            assert call.value.ok, call.value.text()
            return call.value.json()

        open_proposals()
        page.get_by_role("button", name="Suggest features from source").click()
        expect(page.get_by_role("heading", name="Explore projects", exact=True)).to_be_visible()
        artifact = page.request.get(base + "/intelligence/project").json()
        assert artifact["data"]["features"] == []
        proposals = artifact["interpretation"]
        assert proposals["cached"] and proposals["usage"]["requests"] == 0
        inventory = {item["id"]: item["name"] for item in proposals["data"]["proposals"]}
        assert [([inventory[group["proposal_id"]]], [inventory[child] for child in group["behaviors"]])
                for group in proposals["data"]["groups"]] == [
            (["Explore projects"], ["Follow featured project links"]),
            (["Navigate and access the résumé"], []),
            (["Contact the portfolio owner"], []),
        ]
        assert page.request.post(base + "/questions/proposals/" + "0" * 64).status == 404
        assert page.request.post(base.replace(version["id"], repository["id"]) +
                                 "/questions/proposals/" + next(iter(inventory))).status == 404

        result = submit("Explore projects")
        assert result["lesson_status"] == "generated" and not result["cached"]
        assert result["diagnostics"]["generation_attempts"] == 1
        assert len(result["citations"]) == 2
        assert all(item["path"] == "src/components/ProjectIndex.tsx" for item in result["citations"])
        assert [(item["start_line"], item["end_line"]) for item in result["citations"]] == [
            (1, 26), (28, 53)
        ]
        before = len(calls)
        lesson = lesson_for("Explore projects").get_by_role("region", name="Teaching from this answer")
        expect(lesson.get_by_text("The website keeps a list of work", exact=False).first).to_be_visible()
        lesson.screenshot(path=OUT / "lesson-simple.png")
        decision = lesson.get_by_role("region", name="Explore the conditions")
        decision.get_by_text("See all steps", exact=True).first.click()
        decision.get_by_role("button", name="Step 2", exact=True).focus()
        page.keyboard.press("Enter")
        expect(decision.get_by_text("A row gets an open link", exact=False)).to_be_visible()
        depth = lesson.get_by_label("Answer explanation depth")
        for value in ("detailed", "technical"):
            depth.select_option(value)
            expect(decision.get_by_text("ProjectIndex renders a row", exact=False)).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})
        page.emulate_media(reduced_motion="reduce")
        expect(decision.get_by_role("button", name="Step 2", exact=True)).to_have_attribute(
            "aria-current", "step"
        )
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        lesson.screenshot(path=OUT / "lesson-mobile.png")
        with page.expect_response(lambda response: "/files/" in response.url and "start=28" in response.url) as source:
            decision.get_by_role("button", name="src/components/ProjectIndex.tsx:28–53").click()
        assert version["id"] in source.value.url and source.value.ok
        page.locator("#advanced").screenshot(path=OUT / "technical-source.png")
        assert len(calls) == before

        page.reload(wait_until="networkidle")
        open_proposals()
        cached = submit("Explore projects")
        assert cached["cached"] and cached["diagnostics"]["generation_attempts"] == 0
        assert cached["teaching"] == result["teaching"]
        expect(page.get_by_text("Saved lesson", exact=True)).to_be_visible()
        page.get_by_text("Related proposed behaviors", exact=True).click()
        failure = submit("Follow featured project links")
        assert failure["lesson_status"] == "failed" and not failure["teaching"]
        assert failure["diagnostics"]["generation_attempts"] == 1
        assert failure["diagnostics"]["stream"]["http_status"] == 200
        assert failure["generation_error"] is None
        related = lesson_for("Follow featured project links")
        expect(related.get_by_role("button", name="Retry lesson")).to_be_visible()
        expect(related.get_by_text("The lesson could not be generated", exact=False)).to_be_visible()
        expect(related.get_by_text("Mock private provider message", exact=False)).to_have_count(0)
        related.get_by_text("View supporting source", exact=True).click()
        expect(related.get_by_role("button", name="Investigate technically")).to_be_visible()
        expect(related.get_by_role("button", name="src/components/Story.tsx:105–114", exact=False).first).to_be_visible()
        related.screenshot(path=OUT / "mock-provider-failure.png")
        ctx.close()
        browser.close()
    assert sha256((FROZEN / "physical.jsonl").read_bytes()).hexdigest() == frozen
    for label, value in {"scoped": result, "cached": cached, "failure": failure}.items():
        (OUT / f"{label}.json").write_text(json.dumps(value, indent=2), "utf-8")
    print("Chromium verified scoped teaching, zero-call reopening and explicit failure recovery.")


if __name__ == "__main__":
    main()
