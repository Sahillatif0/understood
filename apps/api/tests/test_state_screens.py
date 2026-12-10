from app.intelligence.state_screens import state_screens

RENDER = """
import Views from './views';
function Modal(mode) {
  const Selected = Views[mode];
  return (<Selected />);
}
"""
VIEWS = """
import ItemEditor from './ItemEditor';
const Views = { edit: ItemEditor };
export default Views;
"""
EDITOR = "export default function ItemEditor() { return <input />; }"


def test_literal_imported_registry_links_render_registration_and_component():
    files = {"src/views.jsx": VIEWS, "src/ItemEditor.jsx": EDITOR}

    def lookup(paths):
        found = [(path, files[path]) for path in paths if path in files]
        return found[0] if len(found) == 1 else None

    [item] = state_screens("src/Modal.jsx", RENDER, lookup)
    assert item["state_key"] == "edit"
    assert item["component"] == "ItemEditor"
    assert item["path"] == "src/views.jsx"
    assert item["renderer"]["path"] == "src/Modal.jsx"
    assert item["implementation"] == {"path": "src/ItemEditor.jsx", "line": 1}
    assert "route" not in item and item["roles"] == []
    assert not state_screens("src/Modal.jsx", RENDER.replace("<Selected", "<Other"), lookup)
    assert not state_screens("src/Modal.jsx", RENDER.replace("(mode)", "(Views, mode)"), lookup)
    files["src/views.js"] = VIEWS  # More than one module matches the literal import.
    assert not state_screens("src/Modal.jsx", RENDER, lookup)


def test_open_or_ambiguous_registry_is_not_a_screen_observation():
    for entries in ("...dynamic, edit: ItemEditor", "edit: ItemEditor, edit: ItemEditor"):
        files = {
            "src/views.jsx": VIEWS.replace("edit: ItemEditor", entries),
            "src/ItemEditor.jsx": EDITOR,
        }

        def lookup(paths, files=files):
            return next(((path, files[path]) for path in paths if path in files), None)

        assert not state_screens("src/Modal.jsx", RENDER, lookup)


def test_only_render_connected_class_inputs_and_event_are_reported():
    editor = """
    export default class ItemEditor {
      hidden() { return <h1>Wrong title</h1>; }
      makeFields() {
        const fields = [{label: 'Item name', required: true}];
        return fields;
      }
      send(e) { this.context.onAction('save', {e}); }
      unrelated() { this.context.onAction('other'); }
      content() { return <Form fields={this.makeFields()} onSubmit={e => this.send(e)} />; }
      render() { return <main><h1>Edit item</h1>{this.content()}</main>; }
    }
    """
    files = {"src/views.jsx": VIEWS, "src/ItemEditor.jsx": editor}

    def lookup(paths):
        return next(((path, files[path]) for path in paths if path in files), None)

    [entry] = state_screens("src/Modal.jsx", RENDER, lookup)
    assert entry["heading"] == "Edit item"
    assert [(f["label"], f["required"]) for f in entry["fields"]] == [("Item name", True)]
    assert [a["event"] for a in entry["context_actions"]] == ["save"]
