from pathlib import Path
from textwrap import dedent

from pymap.analyzer import analyze


def write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(dedent(text).lstrip("\n"))


def make_project(tmp_path: Path) -> Path:
    write(tmp_path, "src/pkg/__init__.py", "from .core import run\n")
    write(tmp_path, "src/pkg/core.py", """
        import os
        from . import util
        from .sub.deep import (
            alpha,
            beta,
        )

        def run():
            from .missing import nothing
            return util.helper()
    """)
    write(tmp_path, "src/pkg/util.py", "def helper():\n    return 1\n")
    write(tmp_path, "src/pkg/sub/__init__.py", "")
    write(tmp_path, "src/pkg/sub/deep.py", "alpha = beta = 1\n")
    write(tmp_path, "tests/test_core.py", "import pkg.core\nfrom pkg import util\n")
    write(tmp_path, "broken.py", "def oops(:\n")
    return tmp_path


def test_modules_follow_src_layout(tmp_path):
    proj = analyze(make_project(tmp_path))
    assert proj.files["src/pkg/core.py"].module == "pkg.core"
    assert proj.files["src/pkg/__init__.py"].module == "pkg"
    assert proj.files["tests/test_core.py"].module == "tests.test_core"


def test_relative_and_absolute_imports_resolve(tmp_path):
    proj = analyze(make_project(tmp_path))
    edges = proj.edges()
    assert ("src/pkg/__init__.py", "src/pkg/core.py") in edges
    assert ("src/pkg/core.py", "src/pkg/util.py") in edges  # from . import util -> submodule
    assert ("src/pkg/core.py", "src/pkg/sub/deep.py") in edges
    assert ("tests/test_core.py", "src/pkg/core.py") in edges
    assert ("tests/test_core.py", "src/pkg/util.py") in edges


def test_multiline_import_keeps_all_lines_and_indent(tmp_path):
    proj = analyze(make_project(tmp_path))
    imp = next(i for i in proj.files["src/pkg/core.py"].imports if i.module == ".sub.deep")
    assert (imp.lineno, imp.end_lineno) == (3, 6)
    assert imp.text == "from .sub.deep import (\n    alpha,\n    beta,\n)"


def test_external_unresolved_and_conditional(tmp_path):
    proj = analyze(make_project(tmp_path))
    imps = {i.module: i for i in proj.files["src/pkg/core.py"].imports}
    assert imps["os"].kind == "external"
    missing = imps[".missing"]
    assert missing.kind == "unresolved" and missing.conditional


def test_syntax_error_is_marked_not_raised(tmp_path):
    proj = analyze(make_project(tmp_path))
    assert proj.files["broken.py"].parse_error


def test_symbols_have_body_start(tmp_path):
    proj = analyze(make_project(tmp_path))
    run = next(s for s in proj.files["src/pkg/core.py"].symbols if s.name == "run")
    assert (run.lineno, run.body_start, run.end_lineno) == (8, 9, 10)
