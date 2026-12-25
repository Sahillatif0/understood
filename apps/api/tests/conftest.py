"""Isolate provider consent context when tests call route functions directly."""

import pytest

from app.intelligence import chatgpt, provider_store
from app.intelligence.providers import (
    automatic_generation_allowed,
    remote_source_allowed,
    remote_source_repository,
)


@pytest.fixture(autouse=True)
def isolate_provider_files(monkeypatch, tmp_path):
    """Never load workstation credentials or sharing preferences in tests."""
    monkeypatch.setattr(provider_store, "_storage_dir", lambda: tmp_path)
    monkeypatch.setattr(chatgpt, "_storage", lambda: tmp_path)


@pytest.fixture(autouse=True)
def isolate_request_consent():
    allowed = remote_source_allowed.set(True)
    repository = remote_source_repository.set(None)
    automatic = automatic_generation_allowed.set(True)
    try:
        yield
    finally:
        automatic_generation_allowed.reset(automatic)
        remote_source_repository.reset(repository)
        remote_source_allowed.reset(allowed)
