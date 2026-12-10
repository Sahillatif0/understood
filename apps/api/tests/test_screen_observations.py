from app.intelligence.screen_observations import route_screens


def test_nested_routes_return_direct_component_names_and_indexed_lines():
    source = """import { Route } from 'react-router-dom';
export function App() {
  return <Routes>
    <Route path="/help" element={<Layout/>}>
      <Route index element={<Roster/>}/>
      <Route path="new" element={<AddFamily/>}/>
      <Route path="case/:id" element={<CaseDetail/>}/>
    </Route>
  </Routes>;
}"""
    rows = route_screens("src/App.tsx", source)
    assert [(r["label"], r["route"], r["line"]) for r in rows] == [
        ("Layout", "/help", 4),
        ("Roster", "/help", 5),
        ("AddFamily", "/help/new", 6),
        ("CaseDetail", "/help/case/:id", 7),
    ]
    assert all(r["kind"] == "screen" and r["path"] == "src/App.tsx" for r in rows)


def test_routes_require_unshadowed_runtime_router_binding_and_static_values():
    base = (
        "import { Route as R } from 'react-router-dom';\n"
        "const App = () => <R path='/ok' element={<Page/>}/>;"
    )
    assert [r["label"] for r in route_screens("App.tsx", base)] == ["Page"]
    for source in [
        base.replace("react-router-dom", "unrelated-library"),
        base.replace("const App = ()", "const App = (R)"),
        base.replace("path='/ok'", "path={dynamicPath}"),
        base.replace("element={<Page/>}", "element={condition ? <A/> : <B/>}"),
        base.replace("path='/ok'", "path='/ok' {...overrides}"),
        base.replace("import { Route as R }", "import type { Route as R }"),
        base.replace("import { Route as R }", "import { type Route as R }"),
    ]:
        assert route_screens("App.tsx", source) == []
    assert route_screens("tests/App.tsx", base) == []


def test_dynamic_parent_does_not_invent_a_child_path():
    source = """import {Route} from 'react-router-dom';
const App = () => <Route path={base} element={<Layout/>}>
  <Route path="new" element={<NewPage/>}/>
</Route>;"""
    assert route_screens("App.tsx", source) == []
