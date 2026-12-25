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
    page = browser.new_page(viewport={"width": width, "height": 680 if mobile else 900})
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
            env_hint="example sign-in",
        ),
    ]
    data = {
        "providers": entries,
        "source_sharing": False,
        "sharing_locked": False,
        "chatgpt_sharing_locked": False,
        "source": "none",
    }

    def replay(route):
        req = route.request
        path = urlsplit(req.url).path
        if not req.url.startswith(url + "/"):
            errors.append("Unexpected external request")
            return route.abort()
        if not path.startswith("/api/"):
            return route.continue_()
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
    model = dialog.get_by_label("Chat Model")
    sharing = dialog.get_by_role("checkbox")

    def open_dialog():
        settings.press("Enter")
        expect(
            page.get_by_role(
                "button",
                name=re.compile(
                    "Re-index|Delete project|Allow source sharing|Disable source sharing"
                ),
            )
        ).to_have_count(0)
        page.get_by_role("button", name="Connect AI provider").press("Enter")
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
    key.fill("fixture-only")
    expect(key).to_have_attribute("type", "password")
    model.fill("bad")
    test.click()
    expect(dialog.get_by_role("alert")).to_have_text("Check the model")
    model.fill("sample")
    expect(dialog.get_by_role("alert")).to_have_count(0)
    test.click()
    expect(dialog.get_by_text("Model list reached.", exact=False)).to_be_visible()
    assert dialog.evaluate(
        "d => d.scrollWidth <= d.clientWidth && d.clientHeight <= innerHeight"
    )
    dialog.get_by_role("button", name="returned-model").click()
    expect(dialog.get_by_text("Model list reached.", exact=False)).to_have_count(0)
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
    key.fill("temporary")
    dialog.get_by_label("Base URL").fill("https://other.invalid/v1")
    expect(key).to_have_value("")
    expect(sharing).not_to_be_checked()
    expect(test).to_be_disabled()
    expect(save).to_be_disabled()
    dialog.get_by_role("button", name="Turn off global sharing").click()
    expect(dialog.get_by_text("Global source sharing is off.")).to_be_visible()
    assert writes[-1] == ("POST", "source-sharing", {"enabled": False})
    expect(dialog.get_by_label("Base URL")).to_have_value("https://other.invalid/v1")
    select("chatgpt")
    expect(dialog.get_by_text("Sign-in required")).to_be_visible()
    expect(save).to_be_disabled()
    expect(activate).to_have_count(0)
    select("custom")
    dialog.get_by_label("Base URL").fill("http://127.0.0.1:9999/v1")
    model.fill("local")
    save.click()
    expect(
        dialog.get_by_text("Saved Custom OpenAI-Compatible", exact=False)
    ).to_be_visible()
    assert "api_key" not in writes[-1][2] and not writes[-1][2]["allow_source_sharing"]
    select("openai")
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
            for size in (1280, 360):
                verify(browser, args.url.rstrip("/"), size)
                print(f"Provider settings passed at {size}px")
        finally:
            browser.close()
