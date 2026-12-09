"""Run the prediction UI against a disposable copy of a Next dev route; no inference."""

import argparse
import os
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


def verify(url, executable, output):
    expect.set_options(timeout=20000)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable)
        context = browser.new_context(
            viewport={"width": 1280, "height": 900}, has_touch=True
        )
        requests = []

        def local_only(route):
            if (
                not route.request.url.startswith(url + "/")
                or route.request.method != "GET"
            ):
                requests.append((route.request.method, route.request.url))
                route.abort()
            else:
                route.continue_()

        context.route("**/*", local_only)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + "/prediction-check", wait_until="domcontentloaded")
        expect(page.get_by_role("main")).to_have_attribute("data-hydrated", "true")
        reading = page.get_by_role("region", name="Explore the conditions")
        expect(
            reading.get_by_text("The project row stays visible", exact=False)
        ).to_be_visible()
        expect(
            reading.get_by_role("button", name="Step 2", exact=True)
        ).not_to_be_visible()
        expect(reading.get_by_text("museum label", exact=False)).not_to_be_visible()
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 820})
            practice = page.get_by_text("Try a prediction", exact=True)
            assert practice.bounding_box()["height"] >= 44, (
                f"Practice tap target at {width}px"
            )
            source = reading.get_by_role("button", name="ProjectIndex.tsx", exact=False)
            assert source.bounding_box()["height"] >= 44, (
                f"Citation tap target at {width}px"
            )
            expect(source).to_have_text("Source: ProjectIndex.tsx, line 38")
            source.tap()
            expect(page.get_by_label("Citation target")).to_have_text(
                "src/components/ProjectIndex.tsx:38"
            )
        page.screenshot(path=output / "lesson-initial-mobile.png")
        page.set_viewport_size({"width": 1280, "height": 900})
        reading.get_by_role("button", name="Next step").press("Enter")
        expect(
            reading.get_by_text("A link takes the visitor", exact=False)
        ).to_be_visible()
        reading.get_by_text("See all steps", exact=True).click()
        expect(
            reading.get_by_role("button", name="Step 2", exact=True)
        ).to_have_attribute("aria-current", "step")
        reading.get_by_text("See all steps", exact=True).click()
        reading.get_by_text("See the analogy", exact=True).click()
        expect(reading.get_by_text("museum label", exact=False)).to_be_visible()
        reading.get_by_text("See the analogy", exact=True).click()
        reading.get_by_role("button", name="Previous step").click()
        expect(
            reading.get_by_text("The project row stays visible", exact=False)
        ).to_be_visible()
        exercise = page.get_by_role("region", name="Project links")
        expect(exercise).not_to_be_visible()
        page.get_by_text("Try a prediction", exact=True).press("Enter")
        expect(exercise).to_be_visible()
        status = exercise.get_by_role("status")
        expect(status).to_have_text("")
        exercise.get_by_role("button", name="No", exact=True).press("Enter")
        expect(status).to_contain_text("Not quite. The answer for this sample is yes.")
        exercise.get_by_role("button", name="Switch to Project without a URL").click()
        expect(status).to_have_text("")
        exercise.get_by_role("button", name="No", exact=True).click()
        expect(status).to_contain_text("Correct. The answer for this sample is no.")
        region = page.get_by_role("region", name="Teaching from this answer")
        depth = region.get_by_label("Answer explanation depth")
        depth.select_option("technical")
        expect(status).to_contain_text("checks whether href has a value")
        expect(
            exercise.get_by_text("Sample 2 of 2 · Project without a URL")
        ).to_be_visible()
        exercise.get_by_role(
            "button", name="src/components/ProjectIndex.tsx:38–46", exact=True
        ).click()
        expect(page.get_by_label("Citation target")).to_have_text(
            "src/components/ProjectIndex.tsx:38"
        )
        page.screenshot(path=output / "prediction-desktop.png")
        page.set_viewport_size({"width": 390, "height": 820})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        depth.select_option("simple")
        expect(status).to_contain_text("only gets a link if there is an address")
        exercise.get_by_role("button", name="Switch to Project with a URL").click()
        expect(status).to_have_text("")
        exercise.get_by_role("button", name="Yes", exact=True).click()
        expect(status).to_contain_text("Correct. The answer for this sample is yes.")
        exercise.screenshot(path=output / "prediction-mobile.png")
        page.set_viewport_size({"width": 320, "height": 820})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        verify_held_out(page, url, output)
        verify_reduced_trace(page, url, output)
        assert not requests, requests
        assert not errors, errors
        browser.close()


def verify_held_out(page, url, output):
    page.goto(url + "/prediction-check?held-out", wait_until="domcontentloaded")
    expect(page.get_by_role("main")).to_have_attribute("data-hydrated", "true")
    lesson = page.get_by_role("region", name="Teaching from this answer")
    lesson.get_by_text("Try a prediction", exact=True).press("Enter")
    exercise = lesson.get_by_role("region", name="Resuming a run")
    expect(exercise).to_be_visible()
    expect(
        exercise.get_by_text("Sample 1 of 2 · Paused run with a lock")
    ).to_be_visible()
    expect(exercise.get_by_text("Will the scheduler resume this run?")).to_be_visible()
    status = exercise.get_by_role("status")
    source = exercise.get_by_role("button", name="Source: resume.ts, line 12")
    expect(source).not_to_be_visible()
    exercise.get_by_role("button", name="Yes", exact=True).press("Enter")
    expect(status).to_contain_text("Not quite. The answer for this sample is no.")
    expect(status).to_contain_text("only after its lock is released")
    source.tap()
    expect(page.get_by_label("Citation target")).to_have_text("src/runner/resume.ts:12")
    page.set_viewport_size({"width": 320, "height": 540})
    exercise.get_by_role("button", name="Switch to Paused run without a lock").press(
        "Enter"
    )
    sample = exercise.get_by_text("Sample 2 of 2", exact=False)
    expect(sample).to_be_focused()
    assert sample.evaluate(
        "(el) => { const r = el.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }"
    )
    expect(status).to_have_text("")
    expect(source).not_to_be_visible()
    expect(
        exercise.get_by_text("Sample 2 of 2 · Paused run without a lock")
    ).to_be_visible()
    exercise.get_by_role("button", name="Yes", exact=True).tap()
    expect(status).to_contain_text("Correct. The answer for this sample is yes.")
    lesson.get_by_label("Answer explanation depth").select_option("technical")
    expect(status).to_contain_text('status === "paused" and !locked')
    expect(sample).to_contain_text("Paused run without a lock")
    exercise.get_by_role("button", name="Switch to Paused run with a lock").tap()
    expect(exercise.get_by_text("Sample 1 of 2", exact=False)).to_be_focused()
    expect(status).to_have_text("")
    expect(source).not_to_be_visible()
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 820})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    exercise.screenshot(path=output / "prediction-held-out-mobile.png")


def verify_reduced_trace(page, url, output):
    page.emulate_media(reduced_motion="reduce")
    page.goto(url + "/prediction-check?reduced-trace", wait_until="domcontentloaded")
    expect(page.get_by_role("main")).to_have_attribute("data-hydrated", "true")
    slider = page.get_by_role("slider", name="Execution step")
    play = page.get_by_role("button", name="Play", exact=False)
    pause = page.get_by_role("button", name="Pause", exact=False)
    inspector = page.get_by_role("complementary", name="Synchronized source inspector")
    expect(play).not_to_be_visible()
    expect(slider).to_have_attribute("aria-valuetext", "1 of 3, Validate input")
    page.get_by_role("button", name="Next step", exact=True).press("Enter")
    expect(slider).to_have_attribute("aria-valuetext", "2 of 3, Store the record")
    expect(inspector).to_contain_text("src/step-2.ts")
    expect(inspector).to_contain_text("return step2();")
    page.get_by_role("button", name="Technical", exact=True).tap()
    expect(slider).to_have_attribute("aria-valuetext", "2 of 3, Store the record")
    expect(inspector).to_contain_text("return step2();")
    page.emulate_media(reduced_motion="no-preference")
    expect(play).to_be_visible()
    play.tap()
    expect(pause).to_be_visible()
    page.emulate_media(reduced_motion="reduce")
    expect(pause).not_to_be_visible()
    page.wait_for_timeout(2100)
    expect(slider).to_have_attribute("aria-valuetext", "2 of 3, Store the record")
    page.get_by_role("button", name="Next step", exact=True).tap()
    expect(inspector).to_contain_text("return step3();")
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 820})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=output / "trace-reduced-motion-mobile.png")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", default=13161, type=int)
    p.add_argument("--chromium")
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    web = Path(__file__).resolve().parents[1]
    url = f"http://127.0.0.1:{args.port}"
    # Run only from an isolated checkout. Never replace a pre-existing route.
    route = web / "app" / "prediction-check"
    route.mkdir()
    source = route / "page.tsx"
    try:
        source.write_bytes(
            Path(__file__).with_name("source_prediction_fixture.tsx.txt").read_bytes()
        )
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
                        with urlopen(url + "/prediction-check", timeout=5) as response:
                            if response.status == 200:
                                break
                    except (TimeoutError, URLError):
                        time.sleep(0.25)
                else:
                    raise RuntimeError("The prediction fixture did not become ready.")
                if server.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(log.read().decode(errors="replace"))
                verify(url, args.chromium, output)
            finally:
                if server.poll() is None:
                    server.terminate()
                    server.wait(timeout=15)
    finally:
        source.unlink(missing_ok=True)
        route.rmdir()
    print(
        "Original and held-out prediction cases, feedback, depth, citation handoff and mobile verified without inference."
    )


if __name__ == "__main__":
    main()
