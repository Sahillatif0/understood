from app.intelligence.source_intro import opening_copy

ROUTE = """
import Home from './Home';
export function App() { return <Route path="/" component={Home} /> }
"""
HOME = """
import Header from './Header';
import {connect} from 'react-redux';
class Home {
  render() { return <main><Header /><p>Unrelated navigation text.</p></main>; }
}
export default connect(mapState)(Home);
"""
HEADER = """
const Header = () => {
  if (skip) return null;
  return <header><h1>{title}</h1><p>Read and exchange ideas with other developers.</p></header>;
};
export default Header;
"""
ROOTS = [{"kind": "screen", "route": "/", "component": "Home", "path": "src/App.jsx"}]


def _files(**changes):
    return {"src/App.jsx": ROUTE, "src/Home.jsx": HOME, "src/Header.jsx": HEADER, **changes}


def test_copy_is_linked_to_actual_root_component():
    assert opening_copy(ROOTS, _files()) == {
        "text": "Read and exchange ideas with other developers.",
        "path": "src/Header.jsx",
        "line": 4,
    }


def test_abstains_on_detached_copy_or_multiple_candidates():
    assert opening_copy(ROOTS, _files(**{"src/Home.jsx": HOME.replace("<Header />", "")})) is None
    twin = HEADER.replace(
        "<header><h1>{title}</h1><p>Read and exchange ideas with other developers.</p></header>",
        "<main><header><h1>A</h1><p>Read and exchange ideas with other developers.</p></header>"
        "<header><h1>B</h1><p>Manage all your documents in one place.</p></header></main>",
    ).replace("</header><header>", "</header>\n<header>")
    assert opening_copy(ROOTS, _files(**{"src/Header.jsx": twin})) is None
    assert opening_copy(ROOTS, _files(**{"src/Header.js": HEADER})) is None


def test_requires_the_imported_name_to_be_exported():
    files = _files(
        **{
            "src/App.jsx": ROUTE.replace("import Home", "import {Home}"),
            "src/Home.jsx": HOME.replace("export default connect(mapState)(Home);", ""),
        }
    )
    assert opening_copy(ROOTS, files) is None
    files["src/Home.jsx"] = files["src/Home.jsx"].replace("class Home", "export class Home")
    assert opening_copy(ROOTS, files)["path"] == "src/Header.jsx"


def test_nested_root_declarations_can_share_one_exact_source_description():
    roots = [
        *ROOTS,
        {"kind": "screen", "route": "/", "component": "App", "path": "src/index.jsx"},
    ]
    files = _files(**{"src/index.jsx": "import {App} from './App';"})
    assert opening_copy(roots, files)["path"] == "src/Header.jsx"
