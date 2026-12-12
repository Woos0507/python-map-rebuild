"""Turn an analysed project (and optional test records) into one offline HTML file."""

from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path, PurePosixPath

from .analyzer import Project
from .evidence import match
from .layout import compute_positions

ASSETS = Path(__file__).parent / "assets"
VENDOR = Path(__file__).parent / "vendor"


def group_of(path: str) -> str:
    parts = PurePosixPath(path).parts
    if any(p in ("tests", "test", "testing") for p in parts[:-1]) or parts[-1].startswith("test_") \
            or parts[-1] == "conftest.py":
        return "test"
    if parts[0] == "src" or len(parts) > 1:
        return "source"
    return "other"


def payload(project: Project, records: dict | None, title: str | None = None) -> dict:
    files = project.files
    edges = project.edges()
    labels = {p: PurePosixPath(p).name for p in files}
    positions = compute_positions(labels, list(edges))
    return {
        "title": title or project.root.name,
        "generated": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "files": [
            {
                "id": f.path,
                "label": labels[f.path],
                "group": group_of(f.path),
                "module": f.module,
                "sha256": f.sha256[:12],
                "parseError": f.parse_error,
                "source": f.source,
                "symbols": [s.__dict__ for s in f.symbols],
                "imports": [i.__dict__ for i in f.imports],
            }
            for f in files.values()
        ],
        "edges": [
            {"source": a, "target": b, "lines": sorted({i.lineno for i in imps})}
            for (a, b), imps in sorted(edges.items())
        ],
        "positions": positions,
        "records": match(project, records),
    }


def render(data: dict) -> str:
    template = (ASSETS / "template.html").read_text()
    js = (ASSETS / "app.js").read_text()
    css = (ASSETS / "app.css").read_text()
    cy = (VENDOR / "cytoscape.min.js").read_text()
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    parts = {"/*__CSS__*/": css, "/*__CYTOSCAPE__*/": cy, "/*__APP__*/": js,
             "__DATA__": blob, "__TITLE__": html.escape(data["title"])}
    # one pass over the template only, so inserted code or data is never rescanned for markers
    return re.sub("|".join(re.escape(k) for k in parts), lambda m: parts[m.group(0)], template)
