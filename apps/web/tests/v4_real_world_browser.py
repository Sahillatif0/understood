"""Review the three pinned real-world projects through the offline production UI."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", default="http://127.0.0.1:13022")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    expect.set_options(timeout=25000)
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1440, "height": 900}, record_video_dir=args.output
        )
        page = context.new_page()
        posts = []
        errors = []
        page.on(
            "request",
            lambda request: (
                posts.append(request.url) if request.method == "POST" else None
            ),
        )
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(args.web, wait_until="networkidle")
        assert not page.request.get(f"{args.web}/api/v1/experience/settings").json()[
            "source_sharing"
        ]
        nav = page.get_by_role("navigation", name="Project navigation")
        picker = page.get_by_role("combobox", name="Project", exact=True)
        project_guide = page.get_by_role("region", name="Learn this project")
        advanced = page.locator("#advanced")

        def select(name):
            picker.select_option(label=name)
            nav.get_by_role("button", name="Understand", exact=True).click()
            expect(project_guide).to_be_visible()

        def open_file(path, text):
            advanced.locator(":scope > summary").click()
            advanced.get_by_role("textbox", name="Folder prefix").fill(
                path.rsplit("/", 1)[0]
            )
            advanced.get_by_role("button", name=path, exact=True).click()
            expect(advanced.get_by_text(text, exact=False).first).to_be_visible()
            advanced.screenshot(path=args.output / (path.split("/")[-1] + ".png"))

        select("MyPortfolio")
        expect(
            project_guide.get_by_text("AI Engineer & Full Stack Developer", exact=False)
        ).to_be_visible()
        expect(
            page.get_by_text("No capability was established", exact=False)
        ).to_be_visible()
        project_guide.screenshot(path=args.output / "portfolio-intro.png")
        open_file("src/components/ProjectIndex.tsx", "PROJECTS.map")

        select("TuraVil")
        expect(
            project_guide.get_by_text(
                "does not establish the project's overall purpose", exact=False
            )
        ).to_be_visible()
        expect(
            page.get_by_text("No capability was established", exact=False)
        ).to_be_visible()
        teacher = page.locator(".fg-teacher")
        teacher.locator(":scope > summary").click()
        teacher.get_by_role("button", name="Start with an analogy").click()
        expect(
            teacher.get_by_text("General teaching example", exact=False)
        ).to_be_visible()
        page.set_viewport_size({"width": 390, "height": 844})
        teacher.screenshot(path=args.output / "turavil-generic.png")
        page.set_viewport_size({"width": 1440, "height": 900})
        open_file("src/app/contact/actions.ts", "export async function submitInquiry")

        select("Understood")
        expect(
            project_guide.get_by_text(
                "Understood helps developers understand", exact=False
            )
        ).to_be_visible()
        page.get_by_role(
            "button", name="HTTP operations under /repositories", exact=True
        ).click()
        journey = page.get_by_role("region", name="Follow this feature")
        expect(journey).to_be_visible()
        journey.get_by_label("Journey explanation depth").select_option("technical")
        expect(page.locator(".fg-trace-nodes strong").first).to_be_visible()
        page.screenshot(path=args.output / "understood-import.png")
        trace = page.locator(".fg-trace-scroll")
        page.set_viewport_size({"width": 320, "height": 900})
        expect(trace).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        trace.screenshot(path=args.output / "understood-import-320.png")
        assert not posts, posts
        assert not errors, errors
        context.close()
        page.video.save_as(args.output / "real-world-motion.webm")
        page.video.delete()
        browser.close()
        print("Three real-world projects verified with zero browser POST requests.")


if __name__ == "__main__":
    main()
