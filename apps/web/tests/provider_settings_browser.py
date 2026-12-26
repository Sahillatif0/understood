"""Check first-run provider setup against a production web server, entirely offline."""

import argparse
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

PROVIDERS = "/api/v1/experience/providers"


def provider(identifier, name, auth="api_key", **options):
    return {
        "id": identifier,
        "name": name,
        "description": "Offline fixture",
        "protocol": "openai_compatible",
        "auth_kind": auth,
        "base_url": "https://fixture.invalid/v1",
        "chat_model": "sample",
        "embedding_model": "",
        "suggested_models": ["sample"],
        "supports_embeddings": True,
        "configured": False,
        "saved": False,
        "active": False,
        "has_api_key": False,
        "oauth_ready": False,
        **options,
    }


def verify(browser, url, width):
    mobile = width < 768
    height = 568 if width == 320 else 680 if mobile else 900
    page = browser.new_page(viewport={"width": width, "height": height})
    errors, writes = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    entries = [
        provider("openai", "OpenAI"),
        provider("custom", "Custom OpenAI-Compatible", base_url="", chat_model=""),
        provider(
            "chatgpt",
            "ChatGPT",
            "oauth",
            protocol="chatgpt_responses",
            supports_embeddings=False,
        ),
    ]
    data = {
        "providers": entries,
        "embedding_providers": [
            provider("gemini", "Google Gemini", default_embedding_model="gemini-embedding-2")
        ],
        "source_sharing": False,
        "sharing_locked": False,
        "chatgpt_sharing_locked": False,
        "source": "none",
    }

    login = {"state": "idle"}

    def replay(route):
        req = route.request
        path = urlsplit(req.url).path
        if not req.url.startswith(url + "/"):
            errors.append("Unexpected external request")
            return route.abort()
        if not path.startswith("/api/"):
            return route.continue_()
        if path == PROVIDERS + "/chatgpt/sign-in":
            if req.method == "POST":
                login["state"] = "pending"
            elif req.method == "DELETE":
                login.update(state="failed", message="ChatGPT sign-in cancelled.")
            return route.fulfill(json=login)
        if req.method == "GET":
            fixtures = {
                "/api/v1/repositories": [],
                "/api/v1/local-repository-access": {
                    "supported": False,
                    "approved_roots": [],
                },
                "/api/v1/experience/settings": {
                    "source_sharing": data["source_sharing"]
                },
                PROVIDERS: data,
            }
            if path in fixtures:
                return route.fulfill(json=fixtures[path])
        elif path.startswith(PROVIDERS + "/"):
            action = path.removeprefix(PROVIDERS + "/")
            body = req.post_data_json or {}
            writes.append((req.method, action, body))
            if urlsplit(req.url).query == "role=embedding":
                assert body["embedding_model"] == "gemini-embedding-2"
                assert "chat_model" not in body and body["api_key"] == "vector-only"
                if action == "gemini/test":
                    return route.fulfill(json={"ok": True, "message": "Vector verified."})
                assert action == "gemini"
                data["embedding_providers"][0].update(
                    active=True, configured=True, saved=True, has_api_key=True,
                    embedding_model=body["embedding_model"],
                    last_check={"ok":True, "at":"2026-01-01T00:00:00Z"},
                )
                data["embedding_sharing"] = body["allow_source_sharing"]
                return route.fulfill(json=data)
            if action == "source-sharing":
                data["source_sharing"] = body["enabled"]
            elif action.endswith("/test"):
                if body["chat_model"] == "bad":
                    return route.fulfill(
                        status=422, json={"message": "Check the model"}
                    )
                return route.fulfill(
                    json={
                        "ok": True,
                        "message": "Reached fixture",
                        "models": ["returned-model", "long" * 28],
                    }
                )
            else:
                identifier = action.split("/")[0]
                entry = next(item for item in entries if item["id"] == identifier)
                if req.method == "DELETE":
                    entry.update(
                        saved=False, configured=False, active=False, has_api_key=False
                    )
                    data["source_sharing"] = False
                else:
                    for item in entries:
                        item["active"] = item is entry
                    if action.endswith("/activate"):
                        data["source_sharing"] = body["enabled"]
                    else:
                        entry.update(
                            saved=True,
                            configured=True,
                            base_url=body["base_url"],
                            chat_model=body["chat_model"],
                            has_api_key=bool(body.get("api_key")),
                        )
                        data["source_sharing"] = body["allow_source_sharing"]
            return route.fulfill(json=data)
        errors.append(f"Unexpected API request {req.method} {path}")
        return route.fulfill(status=404, json={"message": "Missing fixture"})

    page.route("**/*", replay)
    page.goto(url, wait_until="networkidle")
    settings = page.locator('summary[aria-label="Settings"]')
    dialog = page.get_by_role("dialog", name="Connect AI provider")
    close = dialog.get_by_role("button", name="Close AI providers dialog")
    save = dialog.get_by_role("button", name="Save & activate")
    test = dialog.get_by_role("button", name="Test connection")
    activate = dialog.get_by_role("button", name="Make active")
    key = dialog.get_by_label("API Key")
    endpoint = dialog.get_by_label("Base URL")
    model = dialog.get_by_label("Chat Model")
    sharing = dialog.get_by_role("checkbox")

    def tab_to(target, reverse=False):
        for _ in range(20):
            if target.evaluate("el => el === document.activeElement"):
                break
            page.keyboard.press("Shift+Tab" if reverse else "Tab")
        expect(target).to_be_focused()
        assert target.evaluate("""el => {
            const r = el.getBoundingClientRect();
            return el.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2));
        }"""), "Focused control is obscured"

    def open_dialog():
        tab_to(settings)
        page.keyboard.press("Enter")
        expect(
            page.get_by_role(
                "button",
                name=re.compile(
                    "Re-index|Delete project|Allow source sharing|Disable source sharing"
                ),
            )
        ).to_have_count(0)
        tab_to(page.get_by_role("button", name="Connect AI provider"))
        page.keyboard.press("Enter")
        expect(close).to_be_focused()
        expect(save).to_be_visible()

    def select(identifier):
        name = next(entry["name"] for entry in entries if entry["id"] == identifier)
        if mobile:
            dialog.get_by_role("combobox", name="Provider").select_option(identifier)
        else:
            dialog.get_by_role("navigation").get_by_role(
                "button", name=re.compile("^" + re.escape(name))
            ).click()
        expect(dialog.get_by_role("heading", name=name, exact=True)).to_be_visible()

    open_dialog()
    expect(save).to_be_disabled()
    tab_to(key)
    page.keyboard.type("fixture-only")
    expect(key).to_have_attribute("type", "password")
    tab_to(model)
    page.keyboard.press("Control+a")
    page.keyboard.type("bad")
    tab_to(sharing)
    page.keyboard.press("Space")
    tab_to(test)
    page.keyboard.press("Enter")
    expect(dialog.get_by_role("alert")).to_have_text("Check the model")
    expect(dialog.get_by_role("alert")).to_be_in_viewport()
    expect(key).to_have_value("fixture-only")
    expect(sharing).to_be_checked()
    assert writes == [
        (
            "POST",
            "openai/test",
            {
                "base_url": "https://fixture.invalid/v1",
                "api_key": "fixture-only",
                "chat_model": "bad",
            },
        )
    ]
    if mobile:
        tab_to(dialog.get_by_role("combobox", name="Provider"), reverse=True)
        page.keyboard.press("ArrowDown")
    else:
        tab_to(
            dialog.get_by_role("button", name="Custom OpenAI-Compatible"), reverse=True
        )
        page.keyboard.press("Enter")
    expect(
        dialog.get_by_role("heading", name="Custom OpenAI-Compatible")
    ).to_be_visible()
    expect(dialog.get_by_role("alert")).to_have_count(0)
    expect(key).to_have_value("")
    expect(sharing).not_to_be_checked()
    if mobile:
        page.keyboard.press("ArrowUp")
    else:
        tab_to(dialog.get_by_role("button", name="OpenAI", exact=True), reverse=True)
        page.keyboard.press("Enter")
    expect(model).to_have_value("bad")
    expect(key).to_have_value("")
    expect(sharing).not_to_be_checked()
    tab_to(key)
    page.keyboard.type("unsaved")
    tab_to(test)
    page.keyboard.press("Enter")
    expect(dialog.get_by_role("alert")).to_have_text("Check the model")
    page.keyboard.press("Escape")
    expect(settings).to_be_focused()
    open_dialog()
    expect(dialog.get_by_role("alert")).to_have_count(0)
    expect(key).to_have_value("")
    expect(model).to_have_value("sample")
    expect(sharing).not_to_be_checked()
    assert len(writes) == 2 and writes[-1][1] == "openai/test"
    key.fill("fixture-only")
    model.fill("bad")
    test.click()
    expect(dialog.get_by_role("alert")).to_have_text("Check the model")
    model.fill("sample")
    expect(dialog.get_by_role("alert")).to_have_count(0)
    test.click()
    expect(dialog.get_by_text("Reached fixture", exact=False)).to_be_visible()
    assert dialog.evaluate(
        "d => d.scrollWidth <= d.clientWidth && d.clientHeight <= innerHeight"
    )
    tab_to(dialog.get_by_role("button", name="returned-model"), reverse=True)
    page.keyboard.press("Enter")
    expect(model).to_be_focused()
    expect(dialog.get_by_text("Reached fixture", exact=False)).to_have_count(0)
    sharing.check()
    save.click()
    expect(dialog.get_by_text("Saved OpenAI as the active provider.")).to_be_visible()
    assert writes[-1] == (
        "POST",
        "openai",
        {
            "base_url": "https://fixture.invalid/v1",
            "api_key": "fixture-only",
            "chat_model": "returned-model",
            "activate": True,
            "allow_source_sharing": True,
        },
    )
    expect(key).to_have_value("")
    sharing.uncheck()
    select("custom")
    select("openai")
    expect(sharing).not_to_be_checked()
    sharing.check()
    key.fill("temporary")
    endpoint.fill("https://other.invalid/v1")
    expect(key).to_have_value("")
    expect(sharing).not_to_be_checked()
    expect(test).to_be_disabled()
    expect(save).to_be_disabled()
    dialog.get_by_role("button", name="Turn off global sharing").click()
    expect(dialog.get_by_text("Global source sharing is off.")).to_be_visible()
    assert writes[-1] == ("POST", "source-sharing", {"enabled": False})
    expect(endpoint).to_have_value("https://other.invalid/v1")
    select("chatgpt")
    expect(dialog.get_by_text("Sign-in required")).to_be_visible()
    signin = dialog.get_by_role("button", name="Sign in with ChatGPT")
    signin.click()
    dialog.get_by_role("button", name="Cancel sign-in").click()
    expect(dialog.get_by_text("ChatGPT sign-in cancelled.")).to_be_visible()
    expect(save).to_be_disabled()
    expect(activate).to_have_count(0)
    signin.click()
    expect(dialog.get_by_role("button", name="Cancel sign-in")).to_be_visible()
    entries[2]["oauth_ready"] = True
    login.update(state="complete")
    expect(dialog.get_by_text("Signed in to ChatGPT.", exact=False)).to_be_visible()
    expect(save).to_be_enabled()
    expect(sharing).not_to_be_checked()
    select("custom")
    endpoint.fill("http://127.0.0.1:9999/v1")
    model.fill("local")
    save.click()
    expect(
        dialog.get_by_text("Saved Custom OpenAI-Compatible", exact=False)
    ).to_be_visible()
    assert "api_key" not in writes[-1][2] and not writes[-1][2]["allow_source_sharing"]
    select("openai")
    expect(endpoint).to_have_value("https://other.invalid/v1")
    expect(activate).to_have_count(0)
    expect(save).to_be_disabled()
    endpoint.fill("https://fixture.invalid/v1")
    model.fill("edited")
    expect(activate).to_have_count(0)
    model.fill("returned-model")
    sharing.check()
    activate.click()
    expect(dialog.get_by_text("Made OpenAI active.")).to_be_visible()
    assert writes[-1] == ("POST", "openai/activate", {"enabled": True})
    select("custom")
    expect(sharing).not_to_be_checked()
    activate.click()
    expect(dialog.get_by_text("Made Custom OpenAI-Compatible active.")).to_be_visible()
    assert writes[-1] == ("POST", "custom/activate", {"enabled": False})
    dialog.get_by_role("button", name=re.compile("^Embeddings ")).click()
    expect(dialog.get_by_label("Embedding Model")).to_have_value("gemini-embedding-2")
    expect(key).to_have_value("")
    key.fill("vector-only")
    test.click()
    expect(dialog.get_by_text("Vector verified.")).to_be_visible()
    sharing.check()
    save.click()
    expect(dialog.get_by_text("Saved Google Gemini", exact=False)).to_be_visible()
    expect(dialog.get_by_text("Connection · Verified", exact=False)).to_be_visible()
    expect(sharing).to_be_checked()
    dialog.get_by_role("button", name=re.compile("^Chat Custom")).click()
    expect(sharing).not_to_be_checked()
    expect(model).to_have_value("local")
    key.fill("unsaved")
    page.keyboard.press("Escape")
    expect(settings).to_be_focused()
    expect(page.locator('input[type="password"]')).to_have_count(0)
    data["sharing_locked"] = True
    open_dialog()
    expect(key).to_have_value("")
    expect(sharing).to_be_disabled()
    dialog.get_by_role("button", name="Disconnect").click()
    expect(dialog.get_by_text("Disconnected Custom OpenAI-Compatible.")).to_be_visible()
    assert writes[-1] == ("DELETE", "custom", {})
    close.click()
    expect(settings).to_be_focused()
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:3000")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for size in (320, 360, 1280):
                verify(browser, args.url.rstrip("/"), size)
                print(f"Provider settings passed at {size}px")
        finally:
            browser.close()
