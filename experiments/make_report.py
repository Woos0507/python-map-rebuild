"""experiments/results/requests-seed*.json -> experiments/REPORT.md (Korean, for the slides)."""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def pct(a: int, b: int) -> str:
    return f"{a / b * 100:.0f}%" if b else "–"


def main(path: str | None = None) -> int:
    src = Path(path) if path else sorted((HERE / "results").glob("requests-seed*.json"))[-1]
    data = json.loads(src.read_text())
    rows, base = data["rows"], data["baseline"]
    ran = [r for r in rows if r["lineKind"] == "ran"]
    never = [r for r in rows if r["lineKind"] == "never"]
    full_caught = [r for r in ran if r["fullDetects"]]
    both = [r for r in full_caught if r["recDetects"]]
    missed_by_rec = [r for r in full_caught if not r["recDetects"]]
    survived = [r for r in ran if not r["fullDetects"]]
    rec_only = [r for r in ran if r["recDetects"] and not r["fullDetects"]]
    rec_counts = [r["recommended"] for r in ran]
    rec_secs = [r["recRun"]["seconds"] for r in ran if r["recRun"]]
    full_secs = [r["fullRun"]["seconds"] for r in ran]
    full_tests = statistics.median(r["fullRun"]["tests"] for r in ran)

    lines = [
        "# 수정 실험 결과: 추천 테스트 vs 전체 테스트 (Requests)",
        "",
        f"- 대상: psf/requests `{data['requestsCommit'][:7]}`, 실행 기록 `{Path(data['records']).name}` (수정 전 소스로 만든 기록)",
        f"- 수정 전 전체 테스트: {base['summary']} ({base['seconds']}초, 직렬 실행)",
        f"- 변경: 한 줄에서 토큰 하나를 바꾼 변경 {len(rows)}개 (시드 {data['seed']})"
        f" = 테스트가 실행한 줄 {len(ran)}개 + 어떤 테스트도 실행하지 않은 줄 {len(never)}개",
        "- 방법: 고치기 전에 그 줄의 추천 테스트를 계산 → 변경 적용 → 추천 테스트만 실행 → 전체 테스트 실행 → 원상 복구",
        "",
        "## 핵심 수치 (테스트가 실행한 줄의 변경 기준)",
        "",
        "| 항목 | 값 |",
        "|---|---:|",
        f"| 전체 테스트가 잡은 변경 | {len(full_caught)} / {len(ran)} |",
        f"| 그중 추천 테스트만으로도 잡은 변경 | **{len(both)} / {len(full_caught)} ({pct(len(both), len(full_caught))})** |",
        f"| 전체는 잡았는데 추천은 놓친 변경 | {len(missed_by_rec)} |",
        f"| 전체 테스트도 못 잡은 변경 | {len(survived)} |",
        f"| 추천 테스트 수 (중앙값 / 최소–최대) | {statistics.median(rec_counts):.0f}개 / {min(rec_counts)}–{max(rec_counts)}개"
        f" (전체 {full_tests:.0f}개 중) |",
        f"| 실행 시간 중앙값 | 추천 {statistics.median(rec_secs):.1f}초 vs 전체 {statistics.median(full_secs):.1f}초 |",
        "",
    ]
    tm_path = src.with_name(f"testmon-seed{data['seed']}.json")
    tm = {r["mutant"]: r for r in json.loads(tm_path.read_text())["rows"]} if tm_path.exists() else {}
    if tm and all(r["mutant"] in tm for r in rows):
        t_caught = [r for r in full_caught if tm[r["mutant"]]["detects"]]
        t_sel = [tm[r["mutant"]]["selected"] for r in ran]
        t_secs = [tm[r["mutant"]]["run"]["seconds"] for r in ran]
        lines += [
            "## 기존 오픈소스 pytest-testmon과 비교 (같은 변경)",
            "",
            "| 항목 | 우리 추천 | pytest-testmon | 전체 테스트 |",
            "|---|---:|---:|---:|",
            f"| 전체가 잡은 {len(full_caught)}개 중 잡은 변경 | {len(both)} | {len(t_caught)} | {len(full_caught)} |",
            f"| 고른 테스트 수 중앙값 | {statistics.median(rec_counts):.0f} | {statistics.median(t_sel):.0f} | {full_tests:.0f} |",
            f"| 실행 시간 중앙값 | {statistics.median(rec_secs):.1f}초 | {statistics.median(t_secs):.1f}초 |"
            f" {statistics.median(full_secs):.1f}초 |",
            f"| 고른 이유를 줄 단위로 보여 주나 | 예 | 아니요 | – |",
            f"| 고치기 전에 미리 볼 수 있나 | 예 | 아니요 (바꾼 뒤 실행) | – |",
            "",
        ]
    if rec_only:
        lines += [f"참고: 추천에서만 실패하고 전체에서는 통과한 변경 {len(rec_only)}개 (테스트 순서·상태 의존 가능성).", ""]
    lines += [
        "## 어떤 테스트도 실행하지 않은 줄을 고친 경우",
        "",
        f"추천할 테스트가 없다고 화면에 표시되는 경우예요. 이 {len(never)}개 변경에서 전체 테스트가 잡은 건"
        f" {sum(r['fullDetects'] for r in never)}개예요. 기록이 없다는 건 테스트가 그 줄을 검사하지 않는다는 신호라서,"
        " 전체 테스트로도 못 잡을 가능성이 높아요.",
        "",
        "## 변경별 결과",
        "",
        "| # | 파일:줄 | 바꾼 코드 | 추천 수 | 추천 | 전체 | 시간(추천/전체) |",
        "|---:|---|---|---:|:-:|:-:|---|",
    ]
    for i, r in enumerate(rows, 1):
        mark = lambda b: "잡음" if b else "–"  # noqa: E731
        rec_t = f"{r['recRun']['seconds']:.1f}s" if r["recRun"] else "–"
        code = r["after"].replace("|", "\\|")
        if len(code) > 60:
            code = code[:57] + "…"
        lines.append(f"| {i} | `{r['path'].removeprefix('src/requests/')}:{r['line']}` | `{code}` | {r['recommended']} |"
                     f" {mark(r['recDetects']) if r['recRun'] else '없음'} | {mark(r['fullDetects'])} |"
                     f" {rec_t} / {r['fullRun']['seconds']:.1f}s |")
    if missed_by_rec:
        lines += ["", "## 추천이 놓친 변경 (분석)", ""]
        for r in missed_by_rec:
            lines.append(f"- `{r['path']}:{r['line']}` `{r['before']}` → `{r['after']}`: 추천 {r['recommended']}개는 통과,"
                         f" 전체에서 실패한 테스트 {', '.join(f[:80] for f in r['fullRun']['failed'][:3])}")
    if survived:
        lines += ["", "## 전체 테스트도 못 잡은 변경", "",
                  "줄을 실행해도 결과를 확인하지 않으면 버그를 못 잡아요. ‘실행했다’와 ‘검사했다’는 다르다는 근거예요.", ""]
        for r in survived:
            lines.append(f"- `{r['path']}:{r['line']}` `{r['before']}` → `{r['after']}` (이 줄을 실행한 테스트 {r['recommended']}개)")
    lines += ["", "## 한계", "",
              "- 변경은 연산자·숫자 토큰 하나만 바꾼 인공 변경이에요. 실제 개발자의 수정과 같지 않아요.",
              "- 표본은 Requests 한 프로젝트, 35개 변경이에요. 다른 프로젝트에서는 결과가 달라질 수 있어요.",
              "- 추천은 ‘과거에 그 줄을 실행한 테스트’예요. 새 코드 경로나 다른 파일의 영향은 놓칠 수 있어서, 마지막엔 전체 테스트가 필요해요.",
              "- 시간은 이 Mac에서 직렬 실행으로 잰 값이에요. 추천 실행에도 pytest 시작 비용이 포함돼요."]
    out = HERE / "REPORT.md"
    out.write_text("\n".join(lines) + "\n")
    print(f"→ {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
