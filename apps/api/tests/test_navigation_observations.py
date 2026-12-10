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
  {'label': 'Quoted keys', 'href': '/quoted'},
];"""
    items = navigation_observations("app/navigation.tsx", source)
    assert [(item["label"], item["line"], item["roles"]) for item in items] == [
        ("Review cases", 2, ["OFFICER"]),
        ("My account", 3, []),
        ("Dynamic roles", 4, []),
        ("Quoted keys", 5, []),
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
        db.add(
            SourceFile(
                version_id=version,
                path="app/routes.tsx",
                language="tsx",
                content_hash="y",
                text=(
                    "import {Route} from 'react-router-dom'; "
                    "const App=()=> <Route path='/home' element={<HomePage/>}/>;"
                ),
            )
        )
        db.flush()
        result = routes.intelligence_navigation(repository, version, db)
    assert checked == [(repository, version)]
    assert [(item["label"], item["path"]) for item in result["items"]] == [
        ("Visible", "app/menu.tsx"),
        ("HomePage", "app/routes.tsx"),
    ]
    assert not result["truncated"]


def test_navigation_cache_is_scoped_by_revision_and_actual_source(monkeypatch):
    from app.intelligence import navigation_index

    calls = []
    monkeypatch.setattr(navigation_index, "route_screens", lambda path, text: [])
    monkeypatch.setattr(
        navigation_index,
        "navigation_observations",
        lambda path, text: calls.append((path, text)) or [{"label": text, "roles": ["reader"]}],
    )
    repo, version = uuid4(), uuid4()
    first = navigation_index.observed_navigation(repo, version, "a.tsx", "first")
    first[0]["roles"].append("mutated")
    assert navigation_index.observed_navigation(repo, version, "a.tsx", "first")[0]["roles"] == [
        "reader"
    ]
    navigation_index.observed_navigation(repo, version, "a.tsx", "changed")
    navigation_index.observed_navigation(repo, uuid4(), "a.tsx", "first")
    navigation_index.observed_navigation(uuid4(), version, "a.tsx", "first")
    assert len(calls) == 4
