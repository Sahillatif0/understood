"""Local, single-account Sign in with ChatGPT proof of concept."""

import argparse
import base64
import ctypes
import json
import math
import os
import re
import secrets
import tempfile
import webbrowser
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event
from time import monotonic, time
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

import httpx
import jwt
from filelock import FileLock, Timeout

from app.intelligence.providers import ProviderUnavailable, source_sharing_permitted

AUTH = "https://auth.openai.com"
API = "https://api.openai.com/v1"
TOKEN = AUTH + "/api/accounts/oauth/token"
DYNAMIC = "dynamic_agent_client"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
REQUIRED = {"resource.invoke", "chatgpt.tokens.use.direct"}
CALLBACK = "/auth/callback"
USAGE_LIMIT = "subscription_sharing_usage_limit_exceeded"
EXPIRED_REFRESH = {
    "invalid_grant",
    "invalid_refresh_token",
    "token_expired",
    "refresh_token_expired",
    "refresh_token_invalidated",
    "refresh_token_reused",
}


def _storage() -> Path:
    root = Path(os.environ["LOCALAPPDATA"]) if os.name == "nt" else Path.home() / ".config"
    directory = root / "Understood" / "chatgpt"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink() or (
        os.name != "nt"
        and (directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077)
    ):
        raise ProviderUnavailable("ChatGPT storage must be private to the local user.")
    return directory


def _dpapi(data: bytes, *, decrypt: bool) -> bytes:
    if os.name != "nt":
        return data

    class DataBlob(ctypes.Structure):
        _fields_ = [("length", ctypes.c_uint32), ("data", ctypes.c_void_p)]

    buffer = ctypes.create_string_buffer(data)
    source = DataBlob(len(data), ctypes.addressof(buffer))
    result = DataBlob()
    crypt = ctypes.windll.crypt32
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    no_ui = 1  # CRYPTPROTECT_UI_FORBIDDEN, with DPAPI scoped to the current user.
    if not operation(ctypes.byref(source), None, None, None, None, no_ui, ctypes.byref(result)):
        raise ProviderUnavailable("Windows could not access local ChatGPT credential storage.")
    try:
        return ctypes.string_at(result.data, result.length)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


def _read(path: Path) -> dict:
    if not path.exists():
        return {}
    if path.is_symlink() or (
        os.name != "nt" and (path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077)
    ):
        raise ProviderUnavailable("ChatGPT credential file must be private to the local user.")
    return json.loads(_dpapi(path.read_bytes(), decrypt=True))


def _write(path: Path, data: dict) -> None:
    protected = _dpapi(json.dumps(data).encode(), decrypt=False)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(protected)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _check(response: httpx.Response) -> None:
    if response.is_success:
        return
    status = response.status_code
    message = {
        401: "ChatGPT authorization expired or was rejected. Sign in again.",
        403: "ChatGPT account, workspace, or model access was denied.",
        429: "ChatGPT usage limit reached. See https://chatgpt.com/settings/usage.",
    }.get(status, f"ChatGPT request returned HTTP {status}.")
    code = None
    try:
        error = response.json().get("error")
        candidate = error.get("code") if isinstance(error, dict) else error
        if isinstance(candidate, str) and candidate in {
            USAGE_LIMIT,
            "subscription_sharing_unsupported_capability",
            "subscription_sharing_user_not_eligible",
            "rate_limit_exceeded",
            "usage_limit_reached",
            "server_error",
            "overloaded",
            "model_overloaded",
            *EXPIRED_REFRESH,
        }:
            code = candidate
    except (ValueError, httpx.ResponseNotRead, AttributeError):
        pass
    if code:
        message += f" Code: {code}."
    raise ProviderUnavailable(message, status=status, code=code)


def _tokens(client: httpx.Client, data: dict, *, previous_scopes: list | None = None) -> dict:
    response = client.post(TOKEN, data={**data, "resource": API})
    _check(response)
    body = response.json()
    granted = body["scope"].split() if "scope" in body else previous_scopes or []
    if not REQUIRED <= set(granted) or body.get("token_type", "").lower() != "bearer":
        raise ProviderUnavailable("ChatGPT did not grant the required plan permissions.")
    if not all(
        isinstance(body.get(k), str) and body[k].strip() and not any(c.isspace() for c in body[k])
        for k in ("access_token", "refresh_token")
    ):
        raise ProviderUnavailable("ChatGPT returned incomplete credentials.")
    expires = body.get("expires_in")
    if type(expires) is not int or expires <= 0:
        raise ProviderUnavailable("ChatGPT returned an invalid token expiry.")
    return {
        "access_token": body["access_token"],
        "refresh_token": body["refresh_token"],
        "id_token": body.get("id_token"),
        "scopes": granted,
        "expires_at": time() + expires,
    }


def _discovery(client: httpx.Client, field: str) -> str:
    response = client.get(AUTH + "/.well-known/openid-configuration")
    _check(response)
    url = response.json().get(field)
    if not isinstance(url, str) or not url.startswith(AUTH + "/"):
        raise ProviderUnavailable("OpenAI authorization metadata was invalid.")
    return url


def _identity(client: httpx.Client, token: str, issued: str, nonce: str) -> str:
    response = client.get(_discovery(client, "jwks_uri"))
    _check(response)
    kid = jwt.get_unverified_header(token).get("kid")
    if not isinstance(kid, str) or not kid:
        raise ProviderUnavailable("ChatGPT ID token is missing its signing key identifier.")
    keys = [key for key in response.json()["keys"] if key.get("kid") == kid]
    if len(keys) != 1:
        raise ProviderUnavailable("ChatGPT ID token signing key could not be verified.")
    claims = jwt.decode(
        token,
        jwt.PyJWK.from_dict(keys[0], algorithm="RS256").key,
        algorithms=["RS256"],
        audience=issued,
        issuer=AUTH,
        options={"require": ["exp", "sub", "nonce", "iat"]},
    )
    if not isinstance(claims["nonce"], str) or not secrets.compare_digest(claims["nonce"], nonce):
        raise ProviderUnavailable("ChatGPT sign-in nonce did not match.")
    if claims.get("azp", issued) != issued or (
        isinstance(claims["aud"], list) and len(claims["aud"]) > 1 and claims.get("azp") != issued
    ):
        raise ProviderUnavailable("ChatGPT ID token authorized party did not match.")
    return claims["sub"]


def _callback(params: dict, state: str, registered: str | None) -> tuple[str, str]:
    if any(len(values) != 1 for values in params.values()):
        raise ProviderUnavailable("Ambiguous ChatGPT authorization callback.")
    values = {key: value[0] for key, value in params.items()}
    if not secrets.compare_digest(values.get("state", "").encode(), state.encode()):
        raise ProviderUnavailable("ChatGPT authorization state did not match.")
    if "error" in values:
        raise ProviderUnavailable("ChatGPT authorization was denied or could not complete.")
    issued = values.get("client_id", registered)
    if (
        not issued
        or issued == DYNAMIC
        or (registered and registered != issued)
        or not values.get("code")
    ):
        raise ProviderUnavailable("ChatGPT authorization did not return a valid registration.")
    return issued, values["code"]


def sign_in(client: httpx.Client, cancelled: Event | None = None) -> None:
    path = _storage() / "session"
    with FileLock(str(path) + ".lock", timeout=5):
        saved = _read(path)
        if "host" not in saved:
            saved["host"] = f"urn:uuid:{uuid4()}"
            _write(path, saved)
        _sign_in(client, path, saved, cancelled)
        clear_model_cache()


def _sign_in(client: httpx.Client, path: Path, saved: dict, cancelled: Event | None = None) -> None:
    def check_cancelled():
        if cancelled is not None and cancelled.is_set():
            raise ProviderUnavailable("ChatGPT sign-in cancelled.")

    check_cancelled()
    state, nonce, verifier = (secrets.token_urlsafe(48) for _ in range(3))
    result = {}

    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *_args):
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            if (
                self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}"
                or url.path != CALLBACK
            ):
                self.send_error(404)
                return
            try:
                result["registration"] = _callback(
                    parse_qs(url.query, keep_blank_values=True), state, saved.get("client_id")
                )
            except ProviderUnavailable as exc:
                result["error"] = exc
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Return to Understood to see the authorization result.")

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        redirect = f"http://127.0.0.1:{server.server_port}{CALLBACK}"
        params = {
            "client_id": saved.get("client_id", DYNAMIC),
            "response_type": "code",
            "redirect_uri": redirect,
            "scope": SCOPES,
            "state": state,
            "nonce": nonce,
            "resource": API,
            "ext_agent_host_id": saved["host"],
            "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(sha256(verifier.encode()).digest())
            .decode()
            .rstrip("="),
        }
        if not saved.get("client_id"):
            params["agent_name_hint"] = "Understood"
        elif saved.get("id_token"):
            params["id_token_hint"] = saved["id_token"]
        if not webbrowser.open(AUTH + "/api/accounts/authorize?" + urlencode(params)):
            raise ProviderUnavailable("Could not open the system browser for ChatGPT sign-in.")
        deadline = monotonic() + 180
        server.timeout = 1
        while not result and monotonic() < deadline:
            check_cancelled()
            server.handle_request()
    if "error" in result:
        raise result["error"]
    if "registration" not in result:
        raise ProviderUnavailable("ChatGPT sign-in timed out.")
    check_cancelled()
    issued, code = result["registration"]
    tokens = _tokens(
        client,
        {
            "client_id": issued,
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": redirect,
            "grant_type": "authorization_code",
        },
    )
    subject = _identity(client, tokens["id_token"], issued, nonce)
    if saved.get("subject", subject) != subject:
        raise ProviderUnavailable(
            "ChatGPT returned a different account than the saved registration."
        )
    check_cancelled()
    _write(path, {**saved, **tokens, "client_id": issued, "subject": subject})


def session_ready(saved: dict) -> bool:
    """Check whether the local session can supply a token, without refreshing it."""
    if not isinstance(saved, dict):
        return False
    scopes = saved.get("scopes")
    expiry = saved.get("expires_at")
    if (
        not isinstance(scopes, list)
        or not all(isinstance(scope, str) for scope in scopes)
        or not REQUIRED.issubset(scopes)
        or type(expiry) not in (int, float)
        or not 0 <= expiry < math.inf
    ):
        return False
    required = "client_id" if expiry <= time() + 60 else "access_token"
    return all(
        isinstance(saved.get(field), str) and bool(saved[field].strip())
        for field in ("refresh_token", required)
    )


def _access_token(client: httpx.Client) -> str:
    path = _storage() / "session"
    try:
        with FileLock(str(path) + ".lock", timeout=5):
            saved = _read(path)
            if not session_ready(saved):
                raise ProviderUnavailable("Sign in to ChatGPT in AI providers first.")
            if saved["expires_at"] <= time() + 60:
                try:
                    fresh = _tokens(
                        client,
                        {
                            "client_id": saved["client_id"],
                            "refresh_token": saved["refresh_token"],
                            "grant_type": "refresh_token",
                        },
                        previous_scopes=saved["scopes"],
                    )
                except ProviderUnavailable as exc:
                    if exc.code in EXPIRED_REFRESH:
                        _write(
                            path,
                            {k: saved[k] for k in ("host", "client_id", "subject") if k in saved},
                        )
                        raise ProviderUnavailable(
                            "ChatGPT session can no longer renew. Sign in again in AI providers.",
                            status=exc.status,
                            code=exc.code,
                        ) from exc
                    raise
                # Retain the previously verified identity token as a later sign-in hint.
                fresh["id_token"] = saved.get("id_token")
                saved.update(fresh)
                _write(path, saved)
            return saved["access_token"]
    except Timeout as exc:
        raise ProviderUnavailable("The local ChatGPT session is busy.") from exc


MODEL_CACHE_TTL_SECONDS = 900.0
_model_cache: dict[str, tuple[float, dict[str, str]]] = {}


def clear_model_cache() -> None:
    _model_cache.clear()


def _models(client: httpx.Client, token: str, *, use_cache: bool = False) -> dict[str, str]:
    cache_key = sha256(token.encode()).hexdigest()
    if use_cache:
        cached = _model_cache.get(cache_key)
        if cached is not None and cached[0] > monotonic():
            return cached[1]
    response = client.get(API + "/models", headers={"Authorization": f"Bearer {token}"})
    _check(response)
    try:
        entries = response.json()["models"]
        if not isinstance(entries, list):
            raise ValueError
        models = {}
        for item in entries:
            if item["visibility"] != "list":
                continue
            slug, name = item["slug"], item["display_name"]
            if not all(isinstance(value, str) and value.strip() for value in (slug, name)):
                raise ValueError
            if token in slug:
                raise ValueError
            models[slug] = name
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        raise ProviderUnavailable("ChatGPT returned an invalid model list.") from exc
    if use_cache:
        if len(_model_cache) >= 16:
            _model_cache.clear()
        _model_cache[cache_key] = (monotonic() + MODEL_CACHE_TTL_SECONDS, models)
    return models


def _events(lines, deadline: float, diagnostics=None):
    data = []
    size = 0
    diagnostics = diagnostics if diagnostics is not None else {}
    started = monotonic()
    for line in lines:
        size += len(line.encode("utf-8"))
        diagnostics["response_bytes"] = size
        if size > 4_000_000:
            diagnostics["termination"] = "response_size_limit"
            raise ProviderUnavailable(
                "ChatGPT response exceeded its size limit.",
                code="response_size_limit",
                diagnostics=diagnostics,
            )
        if monotonic() > deadline:
            diagnostics["termination"] = "total_deadline"
            raise ProviderUnavailable(
                "ChatGPT response exceeded its total time limit.",
                code="total_deadline",
                diagnostics=diagnostics,
            )
        if line.startswith("data:"):
            data.append(line[5:].lstrip())
        elif not line and data:
            event = json.loads("\n".join(data))
            diagnostics["event_count"] = diagnostics.get("event_count", 0) + 1
            diagnostics.setdefault("first_event_ms", round((monotonic() - started) * 1000))
            if event.get("type") == "response.output_text.delta":
                diagnostics.setdefault("first_output_ms", round((monotonic() - started) * 1000))
            yield event
            data.clear()


class ChatGPTResponses:
    last_usage = None
    last_finish_reason = None
    last_model = None

    def __init__(self, model: str, *, source_authorized: bool):
        self.model = model
        self.source_authorized = source_authorized
        self.request_deadline: float | None = None

    def _timeout(self) -> float:
        if self.request_deadline is None:
            return 30.0
        remaining = self.request_deadline - monotonic()
        if remaining <= 0:
            raise ProviderUnavailable("Investigation time limit reached.", code="total_deadline")
        return min(30.0, remaining)

    def _limit_request(self, request: httpx.Request) -> None:
        # Refresh, catalog and stream requests all draw from the same budget.
        request.extensions["timeout"] = httpx.Timeout(self._timeout()).as_dict()

    def generate_structured(self, system: str, payload: dict) -> object:
        return self._generate(system, payload, {"type": "json_object"}, "low")

    def generate_json_schema(
        self,
        system: str,
        payload: dict,
        schema: dict,
        *,
        max_completion_tokens: int = 1000,
        reasoning_effort: str = "low",
    ):
        # The plan-usage endpoint rejects max_output_tokens. Use the existing local input budget
        # and bounded stream; the server does not enforce this workflow's completion allowance.
        return self._generate(
            system,
            payload,
            {
                "type": "json_schema",
                "strict": True,
                "name": "understood_response",
                "schema": schema,
            },
            reasoning_effort,
        )

    def _generate(self, system: str, payload: dict, response_format: dict, reasoning: str):
        started = monotonic()
        self.last_usage = self.last_model = self.last_finish_reason = None
        self.last_diagnostics = {
            "provider": "chatgpt_responses",
            "model": self.model,
            "event_count": 0,
            "response_bytes": 0,
            "retry_count": 0,
            "fallback_count": 0,
        }
        if not self.source_authorized or not source_sharing_permitted():
            raise ProviderUnavailable(
                "Explicit authorization to share source with ChatGPT is required."
            )
        try:
            with httpx.Client(timeout=self._timeout(), trust_env=False) as client:
                if self.request_deadline is not None:
                    client.event_hooks["request"].append(self._limit_request)
                token = _access_token(client)
                catalog = _models(client, token, use_cache=True)
                if self.model not in catalog:
                    # Refresh once on a miss so newly enabled models are visible immediately.
                    catalog = _models(client, token, use_cache=False)
                if self.model not in catalog:
                    raise ProviderUnavailable(
                        "The selected model is absent from the ChatGPT catalog."
                    )
                body = {
                    "model": self.model,
                    "instructions": system,
                    "input": [{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                    "store": False,
                    "stream": True,
                    "reasoning": {"effort": reasoning},
                    "text": {"format": response_format},
                }
                # The prior 60-second total deadline interrupted a real long
                # response; stay below the existing 90-second web proxy limit.
                deadline = monotonic() + 80
                if self.request_deadline is not None:
                    deadline = min(deadline, self.request_deadline)
                with client.stream(
                    "POST",
                    API + "/responses",
                    json=body,
                    headers={"Authorization": f"Bearer {token}"},
                ) as response:
                    self.last_diagnostics["http_status"] = response.status_code
                    request_id = response.headers.get("x-request-id", "")
                    if re.fullmatch(r"req_[A-Za-z0-9]{8,64}", request_id):
                        self.last_diagnostics["request_id"] = request_id
                    if response.is_error:
                        body = bytearray()
                        for chunk in response.iter_bytes(4096):
                            body.extend(chunk)
                            if len(body) >= 16384 or monotonic() > deadline:
                                break
                        _check(httpx.Response(response.status_code, content=bytes(body)))
                    _check(response)
                    chunks = []
                    for event in _events(response.iter_lines(), deadline, self.last_diagnostics):
                        kind = event.get("type")
                        if kind == "response.output_text.delta":
                            chunks.append(event["delta"])
                        elif kind in {"response.failed", "response.incomplete", "error"}:
                            self.last_finish_reason = kind
                            self.last_diagnostics["termination"] = kind
                            error = (
                                event.get("response", {}).get("error")
                                or event.get("error")
                                or event
                            )
                            final = event.get("response") or {}
                            usage = final.get("usage") or {}
                            if isinstance(usage, dict):
                                self.last_usage = {
                                    "prompt_tokens": usage.get("input_tokens")
                                    if isinstance(usage.get("input_tokens"), int)
                                    else None,
                                    "completion_tokens": usage.get("output_tokens")
                                    if isinstance(usage.get("output_tokens"), int)
                                    else None,
                                    "total_tokens": usage.get("total_tokens")
                                    if isinstance(usage.get("total_tokens"), int)
                                    else None,
                                }
                            served = final.get("model")
                            if served == self.model:
                                self.last_model = served
                            self.last_diagnostics["served_model"] = self.last_model
                            self.last_diagnostics["completion_status"] = kind
                            code = error.get("code") if isinstance(error, dict) else None
                            allowed_codes = {
                                "rate_limit_exceeded",
                                "usage_limit_reached",
                                USAGE_LIMIT,
                                "server_error",
                                "overloaded",
                                "model_overloaded",
                            }
                            if code in allowed_codes:
                                self.last_diagnostics["provider_code"] = code
                            self.last_diagnostics["category"] = (
                                "incomplete_response"
                                if kind == "response.incomplete"
                                else "provider_rejection"
                            )
                            if error.get("code") in {
                                "rate_limit_exceeded",
                                "usage_limit_reached",
                                USAGE_LIMIT,
                            }:
                                raise ProviderUnavailable(
                                    "ChatGPT usage limit reached. See https://chatgpt.com/settings/usage.",
                                    status=429,
                                    code=USAGE_LIMIT,
                                )
                            raise ProviderUnavailable("ChatGPT inference failed or was incomplete.")
                        elif kind == "response.completed":
                            final = event["response"]
                            if final.get("status") != "completed":
                                raise ProviderUnavailable("ChatGPT response did not complete.")
                            served = final.get("model")
                            self.last_model = (
                                served
                                if isinstance(served, str)
                                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}", served)
                                else None
                            )
                            self.last_finish_reason = "completed"
                            self.last_diagnostics["termination"] = "completed"
                            self.last_diagnostics["completion_status"] = "completed"
                            self.last_diagnostics["served_model"] = self.last_model
                            usage = final.get("usage") or {}
                            if not isinstance(usage, dict):
                                usage = {}
                            details = usage.get("output_tokens_details") or {}
                            if not isinstance(details, dict):
                                details = {}
                            self.last_usage = {
                                "prompt_tokens": usage.get("input_tokens")
                                if isinstance(usage.get("input_tokens"), int)
                                else None,
                                "completion_tokens": usage.get("output_tokens")
                                if isinstance(usage.get("output_tokens"), int)
                                else None,
                                "completion_tokens_details": {
                                    "reasoning_tokens": details.get("reasoning_tokens")
                                    if isinstance(details.get("reasoning_tokens"), int)
                                    else None
                                },
                                "total_tokens": usage.get("total_tokens")
                                if isinstance(usage.get("total_tokens"), int)
                                else None,
                            }
                            try:
                                result = json.loads("".join(chunks))
                            except ValueError as exc:
                                self.last_diagnostics["termination"] = "invalid_json"
                                raise ProviderUnavailable(
                                    "ChatGPT response contained invalid JSON.",
                                    code="invalid_json",
                                    diagnostics=self.last_diagnostics,
                                ) from exc
                            if not isinstance(result, dict):
                                self.last_diagnostics["termination"] = "invalid_json_object"
                                raise ProviderUnavailable("ChatGPT response is not a JSON object.")
                            return result
                self.last_diagnostics["termination"] = "missing_terminal"
                raise ProviderUnavailable(
                    "ChatGPT stream ended before successful completion.",
                    code="missing_terminal",
                    diagnostics=self.last_diagnostics,
                )
        except ProviderUnavailable as exc:
            self.last_diagnostics.setdefault("termination", exc.code or "provider_error")
            self.last_diagnostics.setdefault(
                "category",
                "transport_failure"
                if exc.code == "total_deadline"
                else "incomplete_response"
                if exc.code in {"response_size_limit", "missing_terminal"}
                else "invalid_response"
                if exc.code == "invalid_json"
                else "provider_rejection",
            )
            if exc.status is not None:
                self.last_diagnostics["http_status"] = exc.status
                if exc.status == 429:
                    self.last_diagnostics["category"] = "rate_limit"
                elif exc.status in {502, 503, 504}:
                    self.last_diagnostics["category"] = "provider_unavailable"
            if exc.code:
                self.last_diagnostics["provider_code"] = exc.code
            self.last_diagnostics["message"] = str(exc)
            exc.diagnostics.update(self.last_diagnostics)
            raise
        except httpx.ConnectTimeout as exc:
            self.last_diagnostics["termination"] = "connect_timeout"
            self.last_diagnostics["category"] = "transport_failure"
            raise ProviderUnavailable(
                "ChatGPT connection timed out.",
                code="connect_timeout",
                diagnostics=self.last_diagnostics,
            ) from exc
        except httpx.ReadTimeout as exc:
            self.last_diagnostics["termination"] = "stream_inactivity_timeout"
            self.last_diagnostics["category"] = "transport_failure"
            raise ProviderUnavailable(
                "ChatGPT stream was inactive for too long.",
                code="stream_inactivity_timeout",
                diagnostics=self.last_diagnostics,
            ) from exc
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            TypeError,
            OSError,
        ) as exc:
            self.last_diagnostics["termination"] = "transport_or_invalid_response"
            self.last_diagnostics["category"] = (
                "transport_failure"
                if isinstance(exc, (httpx.HTTPError, OSError))
                else "invalid_response"
            )
            raise ProviderUnavailable(
                "ChatGPT connection, local session, or response was invalid.",
                diagnostics=self.last_diagnostics,
            ) from exc
        finally:
            self.last_diagnostics["duration_ms"] = round((monotonic() - started) * 1000)
            self.last_diagnostics["finish_reason"] = self.last_finish_reason
            self.last_diagnostics["usage"] = self.last_usage


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Manage Understood's local ChatGPT plan connection."
    )
    parser.add_argument("action", choices=["sign-in", "models", "sign-out"])
    action = parser.parse_args().action
    try:
        path = _storage() / "session"
        with httpx.Client(timeout=15, trust_env=False) as client:
            if action == "models":
                print(json.dumps(_models(client, _access_token(client)), indent=2))
                return
            if action == "sign-in":
                sign_in(client)
                print("ChatGPT account authorized. Use models to see available slugs.")
                return
            with FileLock(str(path) + ".lock", timeout=5):
                saved = _read(path)
                confirmed = not saved.get("refresh_token")
                try:
                    if not confirmed:
                        response = client.post(
                            _discovery(client, "revocation_endpoint"),
                            data={
                                "token": saved["refresh_token"],
                                "token_type_hint": "refresh_token",
                                "client_id": saved["client_id"],
                            },
                        )
                        confirmed = response.status_code == 200 and not response.content
                except (httpx.HTTPError, ProviderUnavailable, ValueError):
                    pass
                finally:
                    retained = {k: saved[k] for k in ("host", "client_id", "subject") if k in saved}
                    _write(path, retained)
                print(
                    "Signed out locally."
                    if confirmed
                    else "Signed out locally. Remote revocation unconfirmed. "
                    "Disconnect in ChatGPT Settings."
                )
    except ProviderUnavailable as exc:
        parser.exit(1, str(exc) + "\n")
    except (
        httpx.HTTPError,
        jwt.PyJWTError,
        ValueError,
        KeyError,
        TypeError,
        OSError,
        Timeout,
    ):
        parser.exit(1, "ChatGPT authorization or protected local storage could not be validated.\n")


if __name__ == "__main__":
    main()
