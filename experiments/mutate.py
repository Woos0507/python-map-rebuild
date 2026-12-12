"""Small, realistic one-token edits ("mutants") on a single source line.

Only real operator/name/number tokens are changed (found with `tokenize`), never text
inside strings or comments, and only edits that still parse are kept.
"""

from __future__ import annotations

import ast
import io
import tokenize
from dataclasses import dataclass

SWAP = {
    "==": "!=", "!=": "==", "<": ">=", ">": "<=", "<=": ">", ">=": "<",
    "and": "or", "or": "and", "True": "False", "False": "True",
    "+": "-", "-": "+",
}


@dataclass
class Mutant:
    path: str
    line: int
    col: int
    old: str
    new: str
    before: str  # the line before the edit
    after: str   # the line after the edit

    @property
    def id(self) -> str:
        return f"{self.path}:{self.line}:{self.col}:{self.old}->{self.new.strip() or '∅'}"


def mutants_for_line(path: str, source: str, line: int) -> list[Mutant]:
    lines = source.splitlines(keepends=True)
    out: list[Mutant] = []
    toks = list(tokenize.generate_tokens(io.StringIO(source).readline))
    for i, t in enumerate(toks):
        if t.start[0] != line or t.end[0] != line:
            continue
        new = None
        if t.type in (tokenize.OP, tokenize.NAME) and t.string in SWAP:
            if t.string in ("+", "-"):
                prev = toks[i - 1] if i else None
                # binary +/- only: the previous token must end an operand
                if not prev or not (prev.type in (tokenize.NAME, tokenize.NUMBER) or prev.string in (")", "]")):
                    continue
                if prev.type == tokenize.NAME and prev.string in ("return", "in", "and", "or", "not", "if", "else"):
                    continue
            new = SWAP[t.string]
        elif t.type == tokenize.NAME and t.string == "not":
            nxt = toks[i + 1] if i + 1 < len(toks) else None
            prev = toks[i - 1] if i else None
            if (nxt and nxt.string == "in") or (prev and prev.string == "is"):
                continue  # "not in" / "is not" handled as operators, skip
            new = ""  # drop the negation
        elif t.type == tokenize.NUMBER and t.string.isdigit():
            new = str(int(t.string) + 1)
        if new is None:
            continue
        text = lines[line - 1]
        s, e = t.start[1], t.end[1]
        if new == "":
            e2 = e + 1 if e < len(text) and text[e] == " " else e
            after = text[:s] + text[e2:]
        else:
            after = text[:s] + new + text[e:]
        candidate = "".join(lines[: line - 1] + [after] + lines[line:])
        try:
            if ast.dump(ast.parse(candidate)) == ast.dump(ast.parse(source)):
                continue
        except SyntaxError:
            continue
        out.append(Mutant(path, line, s, t.string, new, text.rstrip("\n"), after.rstrip("\n")))
    return out


def apply(source: str, m: Mutant) -> str:
    lines = source.splitlines(keepends=True)
    assert lines[m.line - 1].rstrip("\n") == m.before, f"{m.id}: line changed"
    end = "\n" if lines[m.line - 1].endswith("\n") else ""
    lines[m.line - 1] = m.after + end
    return "".join(lines)
