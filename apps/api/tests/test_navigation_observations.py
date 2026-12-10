from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.experience import routes
from app.intelligence.navigation_observations import MAX_SOURCE_BYTES, navigation_observations
from app.repositories.models import SourceFile


def test_navigation_extracts_literal_labels_and_cites_the_declaration():
    source = """const menu = [
  {label: 'Review cases', to: '/review', roles: ['OFFICER']},
  {label: 'My account', href: '/account'},
  {label: 'Dynamic roles', to: '/x', roles: getRoles()},
];"""
    items = navigation_observations("app/navigation.tsx", source)
    assert [(item["label"], item["line"], item["roles"]) for item in items] == [
        ("Review cases", 2, ["OFFICER"]),
        ("My account", 3, []),
        ("Dynamic roles", 4, []),
    ]
    assert all(item["path"] == "app/navigation.tsx" for item in items)


def test_navigation_does_not_invent_dynamic_or_overridden_labels():
    source = """// [{label: 'Fake', to: '/fake'}]
const menu = [
  {label: translate('name'), to: '/a'},
  {label: 'Dynamic path', to: destination},
  {label: 'Spread', to: '/b', ...override},
  {label: 'Duplicate', label: 'Other', to: '/c'},
  {label: 'Escaped\\nlabel', to: '/d'},
];"""
    assert navigation_observations("app/navigation.tsx", source) == []
    assert navigation_observations("app/tests/navigation.tsx", source) == []
    assert navigation_observations("app/navigation.py", source) == []
    assert navigation_observations("app/navigation.tsx", "x" * (MAX_SOURCE_BYTES + 1)) == []


def test_navigation_endpoint_is_revision_scoped(monkeypatch):
    engine = create_engine("sqlite://")
    SourceFile.__table__.create(engine)
    version, other, repository = uuid4(), uuid4(), uuid4()
    checked = []
    monkeypatch.setattr(routes, "get_version", lambda db, repo, rev: checked.append((repo, rev)))
    with Session(engine) as db:
        for rev, path, label in [
            (version, "app/menu.tsx", "Visible"),
            (other, "private/menu.tsx", "Other revision"),
        ]:
            db.add(
                SourceFile(
                    version_id=rev,
                    path=path,
                    language="tsx",
                    content_hash="x",
                    text=f"const menu = [{{label: '{label}', to: '/x'}}];",
                )
            )
        db.flush()
        result = routes.intelligence_navigation(repository, version, db)
    assert checked == [(repository, version)]
    assert [item["label"] for item in result["items"]] == ["Visible"]
    assert result["items"][0]["path"] == "app/menu.tsx"
    assert not result["truncated"]
