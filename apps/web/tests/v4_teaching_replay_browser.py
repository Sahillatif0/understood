"""Check the offline real-project replay in Chromium without provider calls."""

import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

WEB = "http://127.0.0.1:13023"
RECORDS = Path("test-results/v4/real-world/live-pilot")
OUT = Path("test-results/v4/real-world/teaching-integration")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    expect.set_options(timeout=25000)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        posts = []
        page.on(
            "request",
            lambda request: (
                posts.append(request.url) if request.method == "POST" else None
            ),
        )
        page.goto(WEB, wait_until="networkidle")
        api = WEB + "/api/v1"
        assert not page.request.get(api + "/experience/settings").json()[
            "source_sharing"
        ]
        repos = {
            row["name"]: row for row in page.request.get(api + "/repositories").json()
        }

        def base(name):
            repo = repos[name]
            return f"{api}/repositories/{repo['id']}/versions/{repo['latest_version']['id']}"

        def select(name):
            page.get_by_label("Project", exact=True).select_option(label=name)
            page.get_by_role("navigation", name="Project navigation").get_by_role(
                "button",
                name="Understand",
                exact=True,
            ).click()

        select("MyPortfolio")
        page.get_by_text("Explore possible features with AI", exact=True).click()
        propose = page.get_by_role("button", name="Suggest features from source")
        if propose.is_visible():
            propose.click()
        expect(page.get_by_role("heading", name="Browse project work")).to_be_visible()
        expect(
            page.get_by_text("AI proposals · Review against source", exact=True)
        ).to_be_visible()
        summary = page.request.get(base("MyPortfolio") + "/intelligence/project").json()
        assert not summary["data"]["features"]
        assert (
            summary["interpretation"]["cached"]
            and summary["interpretation"]["usage"]["requests"] == 0
        )
        page.locator("details").filter(
            has=page.get_by_text("Explore possible features with AI", exact=True)
        ).last.screenshot(path=OUT / "portfolio-proposal.png")
        select("TuraVil")
        bound = page.request.get(base("TuraVil") + "/intelligence/project").json()
        feature = next(
            item
            for item in bound["data"]["features"]
            if item["candidate_provenance"] == "client_form_action"
        )
        assert feature["trace_target"] == "InquiryForm"
        assert any(
            item["kind"] == "form_action" and item["status"] == "resolved"
            for item in bound["fact_layer"]["relationships"]
        )
        assert {"src/app/contact/inquiry-form.tsx", "src/app/contact/actions.ts"} <= {
            item["path"]
            for item in bound["evidence"]
            if item["id"] in feature["evidence_ids"]
        }
        page.get_by_role("combobox", name="Explore a capability").select_option(
            label=feature["name"]
        )
        expect(page.get_by_role("region", name="Follow this feature")).to_be_visible()
        page.screenshot(path=OUT / "turavil-discovery.png")

        results = {}
        for case in range(1, 7):
            wire = json.loads(
                (RECORDS / f"capture-{case}.json").read_text(encoding="utf-8")
            )
            live = json.loads(
                (RECORDS / f"live-result-{case}.json").read_text(encoding="utf-8")
            )
            url = base(wire["repo"]) + "/questions"
            response = page.request.post(url, data=live["request"], timeout=90000)
            assert response.ok, response.text()
            answer = response.json()
            assert answer["mode"] == "generated", answer.get("generation_error")
            results[str(case)] = answer

        assert results["1"]["uncertainties"] and len(results["1"]["claims"]) == 4
        assert (
            results["6"]["evidence_status"] == "partial"
            and "inbox" in results["6"]["answer"]
        )
        (OUT / "responses.json").write_text(
            json.dumps(results, indent=2), encoding="utf-8"
        )

        def replay(case, name, capability=None):
            select(name)
            if capability:
                page.get_by_role("combobox", name="Explore a capability").select_option(
                    label=capability
                )
            detail = page.get_by_text(
                "Ask about this capability" if capability else "Ask about the project",
                exact=True,
            )
            expect(detail).to_be_visible()
            if not detail.evaluate("(element) => element.parentElement.open"):
                detail.click()
            panel = page.locator("details").filter(has=detail).last
            rec = json.loads(
                (RECORDS / f"live-result-{case}.json").read_text(encoding="utf-8")
            )
            url = base(name) + "/questions"

            def render(route):
                assert (
                    route.request.post_data_json["question"]
                    == rec["request"]["question"]
                )
                route.fulfill(json=results[str(case)])

            page.route(url, render)
            panel.get_by_role("textbox", name="Question", exact=True).fill(
                rec["request"]["question"]
            )
            with page.expect_response(lambda response: response.url == url):
                panel.get_by_role("button", name="Find answer", exact=True).click()
            expect(
                panel.get_by_text("AI-generated answer", exact=False)
            ).to_be_visible()
            page.unroute(url, render)
            return panel

        panel = replay(2, "TuraVil", feature["name"])
        lesson = panel.get_by_role("region", name="Teaching from this answer")
        decision = lesson.get_by_role("region", name="Explore the conditions")
        count = len(posts)
        decision.get_by_text("See all steps", exact=True).first.click()
        decision.get_by_role("button", name="Step 2").focus()
        page.keyboard.press("Enter")
        expect(decision.get_by_text("timeout", exact=False)).to_be_visible()
        lesson.get_by_label("Answer explanation depth").select_option("technical")
        expect(
            decision.get_by_role("button", name="src/app/contact/actions.ts:21–58")
        ).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})
        page.emulate_media(reduced_motion="reduce")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert (
            decision.locator(".fg-journey-description").evaluate(
                "(el)=>getComputedStyle(el).animationName"
            )
            == "none"
        )
        lesson.screenshot(path=OUT / "turavil-decision-390.png")
        decision.get_by_role("button", name="src/app/contact/actions.ts:21–58").click()
        expect(
            page.locator("#advanced")
            .get_by_text("export async function submitInquiry", exact=False)
            .first
        ).to_be_visible()
        assert len(posts) == count
        page.locator("#advanced").screenshot(path=OUT / "turavil-technical-source.png")

        panel = replay(3, "Understood", "HTTP operations under /repositories")
        lesson = panel.get_by_role("region", name="Teaching from this answer")
        expect(
            lesson.get_by_text("A library gives a receipt", exact=False)
        ).to_be_visible()
        count = len(posts)
        lesson.get_by_text("Try a general example", exact=True).click()
        lesson.get_by_role("button", name="Try a prediction", exact=True).click()
        lesson.get_by_role(
            "button", name="Takes the alternate path", exact=True
        ).click()
        expect(
            lesson.get_by_role("status").filter(has_text="Look at the middle step")
        ).to_be_visible()
        lesson.get_by_label("Answer explanation depth").select_option("detailed")
        assert len(posts) == count
        lesson.screenshot(path=OUT / "import-analogy.png")

        panel = replay(4, "Understood", "HTTP operations under /repositories")
        expect(
            panel.get_by_role("region", name="Read the implementation")
        ).to_be_visible()
        expect(
            panel.get_by_text("A library gives a receipt", exact=False)
        ).to_have_count(0)
        panel.get_by_role("region", name="Teaching from this answer").screenshot(
            path=OUT / "import-alternative.png"
        )
        print(
            "Six recorded answers revalidated. Mock teaching interactions issued zero POST requests."
        )
        browser.close()


if __name__ == "__main__":
    main()
