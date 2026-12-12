"""python -m pymap PROJECT_ROOT [-r records.json] [-o map.html] [--exclude DIR ...]"""

from __future__ import annotations

import argparse
from pathlib import Path

from .analyzer import analyze
from .build import payload, render
from .evidence import load_records


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m pymap", description="Python 의존성 지도 HTML 만들기 (코드는 실행하지 않음)")
    ap.add_argument("root", help="분석할 프로젝트 폴더")
    ap.add_argument("-r", "--records", help="collect.py로 만든 테스트 실행 기록 (records.json)")
    ap.add_argument("-o", "--output", default="map.html")
    ap.add_argument("--exclude", action="append", default=[], help="뺄 폴더 (여러 번 가능), 예: --exclude docs")
    ap.add_argument("--title")
    args = ap.parse_args(argv)

    project = analyze(args.root)
    for ex in args.exclude:
        ex = ex.strip("/") + "/"
        project.files = {k: v for k, v in project.files.items() if not k.startswith(ex)}
    records = load_records(args.records) if args.records else None
    data = payload(project, records, args.title)
    Path(args.output).write_text(render(data))
    rec = data["records"]
    msg = f"파일 {len(data['files'])}개, 연결 {len(data['edges'])}개"
    if rec:
        c = rec["counts"]
        msg += f", 실행 기록: 일치 {c['ok']} · 버전 다름 {c['version-mismatch']} · 기록 없음 {c['no-record']}"
    print(f"{msg} → {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
