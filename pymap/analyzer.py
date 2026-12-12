"""Read a folder of Python files with the AST and find which file imports which.

Nothing here runs the analysed code: files are only read and parsed.
"""

from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass, field
from pathlib import Path

SKIP_DIRS = {
    ".git", ".hg", ".venv", "venv", "env", "__pycache__", "build", "dist",
    ".tox", ".nox", ".eggs", "node_modules", ".mypy_cache", ".pytest_cache",
}


@dataclass
class ImportRef:
    lineno: int
    end_lineno: int
    text: str  # the statement's source lines, indentation kept, all lines of a multi-line import
    module: str  # as written, with leading dots for relative imports
    names: list[str]
    targets: list[str]  # project files this statement brings in (relative paths)
    kind: str  # "internal" | "external" | "unresolved"
    conditional: bool  # inside a function, if, try or with block


@dataclass
class Symbol:
    name: str  # qualified, e.g. "Session.request"
    kind: str  # "function" | "class"
    lineno: int  # first line, decorators included
    end_lineno: int
    body_start: int  # first line of the body (after the signature)


@dataclass
class FileInfo:
    path: str  # relative to the project root, with "/"
    module: str
    sha256: str
    source: str
    symbols: list[Symbol] = field(default_factory=list)
    imports: list[ImportRef] = field(default_factory=list)
    parse_error: str | None = None


@dataclass
class Project:
    root: Path
    files: dict[str, FileInfo]

    def edges(self) -> dict[tuple[str, str], list[ImportRef]]:
        """(importer, imported) -> the import statements behind that arrow."""
        out: dict[tuple[str, str], list[ImportRef]] = {}
        for f in self.files.values():
            for imp in f.imports:
                for t in imp.targets:
                    if t != f.path and t in self.files:  # skip files left out with --exclude
                        out.setdefault((f.path, t), []).append(imp)
        return out


def sha256_text(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_py_files(root: Path) -> list[Path]:
    found = []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel.parts[:-1]):
            continue
        found.append(p)
    return found


def module_name(rel: Path, source_roots: list[Path]) -> str:
    """Dotted module name of a file, measured from the deepest source root that holds it."""
    for sr in source_roots:  # deepest first
        try:
            sub = rel.relative_to(sr)
        except ValueError:
            continue
        parts = list(sub.with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            parts = parts[:-1]
        return ".".join(parts)
    raise ValueError(rel)


def _source_roots(root: Path) -> list[Path]:
    roots = [Path(".")]
    if (root / "src").is_dir():
        roots.insert(0, Path("src"))  # src layout: src/pkg/x.py is module pkg.x
    return roots


class _Collector(ast.NodeVisitor):
    def __init__(self, lines: list[str]):
        self.lines = lines
        self.raw_imports: list[tuple[ast.stmt, bool]] = []
        self.symbols: list[Symbol] = []
        self._scope: list[str] = []
        self._guard = 0  # depth of function/if/try/with blocks

    def _text(self, node: ast.stmt) -> str:
        end = node.end_lineno or node.lineno
        return "\n".join(self.lines[node.lineno - 1:end])

    def visit_Import(self, node):
        self.raw_imports.append((node, self._guard > 0))

    def visit_ImportFrom(self, node):
        self.raw_imports.append((node, self._guard > 0))

    def _symbol(self, node, kind):
        start = min([node.lineno] + [d.lineno for d in node.decorator_list])
        body_start = node.body[0].lineno if node.body else node.lineno
        qual = ".".join(self._scope + [node.name])
        self.symbols.append(Symbol(qual, kind, start, node.end_lineno or node.lineno, body_start))
        self._scope.append(node.name)
        if kind == "function":
            self._guard += 1
        self.generic_visit(node)
        if kind == "function":
            self._guard -= 1
        self._scope.pop()

    def visit_FunctionDef(self, node):
        self._symbol(node, "function")

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self._symbol(node, "class")

    def _guarded(self, node):
        self._guard += 1
        self.generic_visit(node)
        self._guard -= 1

    visit_If = visit_Try = visit_With = visit_AsyncWith = _guarded
    if hasattr(ast, "TryStar"):
        visit_TryStar = _guarded


def analyze(root: str | Path) -> Project:
    root = Path(root).resolve()
    source_roots = _source_roots(root)
    paths = find_py_files(root)

    files: dict[str, FileInfo] = {}
    by_module: dict[str, str] = {}
    trees: dict[str, tuple[ast.AST | None, _Collector | None]] = {}

    for p in paths:
        rel = p.relative_to(root)
        data = p.read_bytes()
        source = data.decode("utf-8", errors="replace")
        info = FileInfo(rel.as_posix(), module_name(rel, source_roots), sha256_text(data), source)
        files[info.path] = info
        by_module.setdefault(info.module, info.path)
        try:
            tree = ast.parse(source, filename=str(rel))
        except SyntaxError as e:
            info.parse_error = f"{e.msg} ({e.lineno}행)"
            trees[info.path] = (None, None)
            continue
        col = _Collector(source.splitlines())
        col.visit(tree)
        info.symbols = col.symbols
        trees[info.path] = (tree, col)

    top_names = {m.split(".")[0] for m in by_module if m}

    def lookup(dotted: str) -> str | None:
        """Longest prefix of a dotted name that is a project module."""
        parts = dotted.split(".")
        while parts:
            hit = by_module.get(".".join(parts))
            if hit:
                return hit
            parts.pop()
        return None

    for path, (tree, col) in trees.items():
        if col is None:
            continue
        info = files[path]
        is_pkg = path.endswith("__init__.py")
        package = info.module if is_pkg else info.module.rpartition(".")[0]
        for node, cond in col.raw_imports:
            text = col._text(node)
            end = node.end_lineno or node.lineno
            targets: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
                for n in names:
                    t = lookup(n)
                    if t and t not in targets:
                        targets.append(t)
                written = ", ".join(names)
                level = 0
                base_top = names[0].split(".")[0]
            else:
                level = node.level or 0
                names = [a.name for a in node.names]
                written = "." * level + (node.module or "")
                if level:
                    pkg_parts = package.split(".") if package else []
                    if level - 1 > len(pkg_parts):
                        base = None
                    else:
                        keep = pkg_parts[: len(pkg_parts) - (level - 1)]
                        base = ".".join(keep + ([node.module] if node.module else []))
                else:
                    base = node.module
                base_top = (base or "").split(".")[0]
                if base is not None:
                    for n in names:
                        sub = by_module.get(f"{base}.{n}" if base else n)
                        if sub and sub not in targets:
                            targets.append(sub)
                    if not targets or any(
                        by_module.get(f"{base}.{n}" if base else n) is None for n in names
                    ):
                        # absolute: longest project prefix (requests.packages.urllib3 -> packages.py,
                        # which aliases modules at runtime); relative: exact match only
                        t = (lookup(base) if not level else by_module.get(base)) if base else None
                        if t and t not in targets:
                            targets.append(t)
            if targets:
                kind = "internal"
            elif level or base_top in top_names:
                kind = "unresolved"
            else:
                kind = "external"
            info.imports.append(ImportRef(node.lineno, end, text, written, names, targets, kind, cond))
        info.imports.sort(key=lambda i: i.lineno)

    return Project(root, files)
