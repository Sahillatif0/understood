import pytest

from app.ingestion.discovery import candidate, discover
from app.ingestion.models import Deadline, Language, Limits
from app.intelligence.source_intro import html_opening_copy, opening_copy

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


def test_can_index_and_quote_entry_metadata_without_readme():
    limits = Limits()
    path = "client/index.html"
    source = """<!doctype html>
<html><head>
<title>Demo</title>
<meta content="Track orders &amp; schedule collections." name="description">
</head><body><div id="app"></div></body></html>
"""
    assert candidate(path, len(source), limits)
    assert not candidate("client/dist/index.html", len(source), limits)
    assert not candidate("client/entire-manual.html", len(source), limits)
    files = discover([(path, source.encode())], limits, Deadline(limits.timeout_seconds))
    assert files[0].language == Language.HTML
    assert html_opening_copy([(file.path, file.text) for file in files]) == {
        "text": "Track orders & schedule collections.",
        "line": 4,
        "path": path,
        "origin": "html_metadata",
    }


@pytest.mark.parametrize(
    "source",
    [
        '<head><!--<meta name="description" content="Unrelated commented text.">--></head>',
        '<head><template><meta name="description" content="Not live metadata."></template></head>',
        '<head></head><body><meta name="description" content="Not the document metadata."></body>',
        '<head><meta name="description" content="Web site created using create-react-app"></head>',
        '<head><meta name="description" content="An entry document needs one description.">'
        '<meta name="description" content="A second description is ambiguous."></head>',
    ],
)
def test_abstains_where_html_does_not_declare_one_useful_description(source):
    assert html_opening_copy([("index.html", source)]) is None


def test_two_candidate_documents_are_ambiguous_even_if_only_one_has_metadata():
    source = (
        '<head><meta name="description" content="Track orders and schedule collections."></head>'
    )
    assert html_opening_copy([("site/index.html", source), ("another/index.html", "")]) is None


def test_readme_opening_uses_prose_and_preserves_the_first_source_line():
    from app.intelligence.source_intro import readme_opening_copy

    lines = [
        "# Notes",
        "[![Build](badge.svg)](ci)",
        "```sh",
        "this sample command should never count as an introduction",
        "```",
        "",
        "Notes keeps a shared record of team decisions.",
        "It groups related decisions into a searchable journal.",
        "",
        "## Installation",
    ]
    assert readme_opening_copy("README.md", lines) == {
        "text": f"{lines[6]} {lines[7]}",
        "path": "README.md",
        "line": 7,
        "origin": "readme",
    }
    assert readme_opening_copy("README.md", lines[-1:] + lines[6:8]) is None
