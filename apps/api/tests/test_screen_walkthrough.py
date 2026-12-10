from app.intelligence.screen_walkthrough import component_binding, parse_screen, screen_walkthrough


def test_named_lazy_component_keeps_input_and_action_evidence():
    router = parse_screen(
        "src/routes.tsx",
        """const Add = lazy(() => import('./Entry').then((m) => ({ default: m.Entry })));""",
    )
    paths, name = component_binding("src/routes.tsx", router, "Add")
    assert name == "Entry" and "src/Entry.tsx" in paths
    tree = parse_screen(
        "src/Entry.tsx",
        """export function Entry() {
          async function saveItem() {
            const result = await api.post<{id: string}>('/items', body);
          }
          return <><input value={name} onChange={(e) => setName(e.target.value)}/>
            <button disabled={!name} onClick={() => void saveItem()}>Save</button>
          </>;
        }""",
    )
    result = screen_walkthrough(tree, "src/Entry.tsx", name)
    assert result["fields"] == [{"label": "Name", "line": 5}]
    action = result["actions"][0]
    assert action["disabled_when"] == "!name"
    assert action["handler_line"] == 2
    assert action["requests"] == [{"method": "POST", "target": "/items", "line": 3}]


def test_does_not_pair_an_indirect_action_with_a_request():
    tree = parse_screen(
        "src/Entry.jsx",
        """export function Entry() {
         function save() { api.post('/items', body); }
         return <button {...options} onClick={save}>Save</button>;
        }""",
    )
    assert screen_walkthrough(tree, "src/Entry.jsx", "Entry") is None
    assert screen_walkthrough(tree, "src/Entry.jsx", "AnotherScreen") is None


def test_skips_nonlocal_named_imports():
    tree = parse_screen("App.tsx", "import {Screen as Start} from '@external/ui';")
    assert component_binding("App.tsx", tree, "Start") == ([], "Start")
