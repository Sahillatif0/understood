from app.ingestion.models import Language, SourceFile
from app.parsing.contracts import AnalysisStatus, Diagnostic, FileAnalysis, LanguageParser
from app.parsing.javascript import GRAMMARS, JavaScriptParser
from app.parsing.python import PythonParser

PARSERS: dict[Language, LanguageParser] = {
    Language.PYTHON: PythonParser(),
    **dict.fromkeys(GRAMMARS, JavaScriptParser()),
}


def analyze_file(source: SourceFile) -> FileAnalysis:
    parser = PARSERS.get(source.language)
    if parser is None:
        return FileAnalysis(
            AnalysisStatus.UNSUPPORTED,
            source.path,
            source.content_hash,
            diagnostics=(Diagnostic("unsupported_language", "No parser for this file language."),),
        )
    return parser.parse(source)
