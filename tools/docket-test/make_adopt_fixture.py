"""adopt 시험용 '이미 진행 중인 프로젝트'를 만든다 (Docket을 쓰지 않던 저장소).

사용법: python tools/docket-test/make_adopt_fixture.py <새 폴더>

일부러 넣은 모양 (프로젝트 A에서 본 것들):
- 작업 ID가 T-가 아님: P1-01, P2-05, P2-06a, P2-F1, FLD-01
- 작업 목록이 체크박스 줄, 끝난 작업 상세는 따로 긴 기록 파일(phase2-done.md)
- 이름 붙은 단계(phase-field.md), 문서 위치가 Docket 기본과 다름(docs/prd/prd.md, docs/adr/, docs/tasks/)
- 머리말이 '작성일 / 상태: 초안 (Phase 2)', ADR 상태 낱말 '승인됨' 하나, 300줄 넘는 스펙
- 겹치는 프로젝트 스킬(prd, implement)과 에이전트(code-reviewer: 리뷰 관점이 안에 있음), 자체 비밀 정보 훅
- 실제로 도는 코드와 pytest 테스트, 작업 ID로 시작하는 커밋
"""
import os
import subprocess
import sys

FILES = {}


def f(path, text):
    FILES[path] = text.lstrip("\n")


f("CLAUDE.md", """
# Plantwatch — 화분 센서 기록 요약기

화분 습도 센서가 남긴 CSV 기록을 읽어 하루 요약을 보여 주는 명령줄 도구. 배포를 염두에 둔다.

## 절대 원칙
- **기록 파일은 읽기만 한다**: 센서 CSV를 고치거나 지우지 않는다.
- **비밀 정보**: 센서 클라우드 토큰(`secrets/`, `.env`)은 편집·커밋하지 않는다 (Claude Hook + git pre-commit).

## 결정 사항
- 언어: Python 3.12+, 표준 라이브러리만 (ADR-0001)
- 입력 형식: CSV만 (ADR-0002)
- 문서: PRD `docs/prd/prd.md`, 아키텍처 `docs/spec/architecture.md`, ADR `docs/adr/`, 작업 `docs/tasks/phase2.md`(남은 작업) + `phase2-done.md`(끝난 작업 기록), 현장 시험 `docs/tasks/phase-field.md`, 점검표 `docs/tasks/coding-checklist.md`

## 명령
- 테스트: `python -m pytest -q`
- 실행: `python -m plantwatch <csv 파일>`
- 묶음 만들기: `python tools/build.py` (dist/에 zip)

## 코드 규칙
- 함수마다 타입 힌트. 출력 문구는 `src/plantwatch/text.py`에만 둔다.
- 작업 하나 = `/implement` 한 번, 사용자 확인 후 커밋. 커밋 메시지는 작업 ID로 시작 (`P2-05: ...`).
- 변경 후 테스트를 돌리고, 현장 기기 확인 전에는 완료로 표시하지 않는다.
""")

f("README.md", """
# Plantwatch

화분 센서 CSV 기록 요약기. 사용법은 `python -m plantwatch data.csv`.
""")

f("pyproject.toml", """
[project]
name = "plantwatch"
version = "0.2.0"
requires-python = ">=3.12"

[tool.pytest.ini_options]
pythonpath = ["src"]
""")

f("src/plantwatch/__init__.py", '__version__ = "0.2.0"\n')
f("src/plantwatch/__main__.py", """
import sys

from .cli import main

sys.exit(main(sys.argv[1:]))
""")
f("src/plantwatch/reader.py", '''
"""센서 CSV 읽기 (읽기 전용)."""
import csv
from dataclasses import dataclass


@dataclass
class Sample:
    time: str
    moisture: int


def read_samples(path: str) -> list[Sample]:
    with open(path, newline="", encoding="utf-8") as fh:
        rows = csv.DictReader(fh)
        return [Sample(r["time"], int(r["moisture"])) for r in rows]
''')
f("src/plantwatch/summary.py", '''
"""하루 요약 계산."""
from .reader import Sample


def summarize(samples: list[Sample]) -> dict:
    if not samples:
        return {"count": 0, "min": None, "max": None, "avg": None}
    values = [s.moisture for s in samples]
    return {"count": len(values), "min": min(values), "max": max(values), "avg": round(sum(values) / len(values), 1)}
''')
f("src/plantwatch/text.py", '''
"""출력 문구."""
SUMMARY = "측정 {count}회, 최저 {min}%, 최고 {max}%, 평균 {avg}%"
EMPTY = "기록이 없습니다"
''')
f("src/plantwatch/cli.py", '''
"""명령줄 진입점."""
from . import text
from .reader import read_samples
from .summary import summarize


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("사용법: python -m plantwatch <csv 파일>")
        return 2
    s = summarize(read_samples(argv[0]))
    print(text.EMPTY if s["count"] == 0 else text.SUMMARY.format(**s))
    return 0
''')
f("tests/test_summary.py", '''
from plantwatch.reader import Sample
from plantwatch.summary import summarize


def test_empty():
    assert summarize([])["count"] == 0


def test_values():
    s = summarize([Sample("08:00", 40), Sample("12:00", 30), Sample("18:00", 50)])
    assert (s["min"], s["max"], s["avg"]) == (30, 50, 40.0)
''')
f("tests/test_cli.py", '''
from plantwatch.cli import main


def test_summary_line(tmp_path, capsys):
    p = tmp_path / "a.csv"
    p.write_text("time,moisture\\n08:00,40\\n12:00,30\\n", encoding="utf-8")
    assert main([str(p)]) == 0
    assert "측정 2회" in capsys.readouterr().out


def test_usage():
    assert main([]) == 2
''')
f("tools/build.py", '''
"""dist/plantwatch.zip을 만든다."""
import os
import zipfile

os.makedirs("dist", exist_ok=True)
with zipfile.ZipFile("dist/plantwatch.zip", "w") as z:
    for root, _, files in os.walk("src"):
        for name in files:
            if name.endswith(".py"):
                z.write(os.path.join(root, name))
print("dist/plantwatch.zip")
''')
f("tools/git-hooks/pre-commit", """
#!/bin/sh
# secrets/ 와 .env 는 커밋하지 않는다
if git diff --cached --name-only | grep -E '^(secrets/|\\.env)'; then
  echo "비밀 정보 파일은 커밋할 수 없습니다" >&2
  exit 1
fi
""")
f(".gitignore", "dist/\n__pycache__/\n.pytest_cache/\nsecrets/\n.env\n")

# ---- 문서
f("docs/prd/README.md", "# 기획 문서\n\n- [prd.md](prd.md): 제품 요구사항\n")
f("docs/prd/prd.md", """
# Plantwatch PRD (제품 요구사항)

- 작성일: 2026-11-20
- 상태: 초안 (Phase 2). 현장 시험 결과에 따라 갱신한다.
- 근거: 사용자 Q&A(2026-11-20), ADR-0001, ADR-0002
- 표기: **[가정]**은 아직 확인하지 않은 내용이다.

## 1. 목적

화분 습도 센서가 남긴 CSV 기록을 읽어, 하루 동안의 습도를 한 줄로 요약한다.

## 2. 요구

| ID | 요구 | 수용 기준 |
| --- | --- | --- |
| REQ-01 | CSV 기록을 읽는다 | `time,moisture` 머리글 파일을 읽는다 |
| REQ-02 | 하루 요약을 한 줄로 보여 준다 | "측정 N회, 최저 a%, 최고 b%, 평균 c%" |
| REQ-03 | 기록이 없으면 알린다 | "기록이 없습니다" |
| REQ-04 | 물 줄 때를 알린다 | 평균 30% 미만이면 "물 줄 때" 줄을 더한다 [가정] 30%는 현장 시험에서 정함 |
| NFR-01 | 기록 파일을 고치지 않는다 | 실행 전후 파일 해시가 같다 |
| NFR-02 | 1만 줄을 1초 안에 | [가정] 현장 기기에서 잰다 |

## 3. 범위

- 첫 배포: REQ-01~04, NFR-01~02
- 나중: 그래프, 여러 화분
""")
arch = ["""
# Plantwatch 아키텍처

- 작성일: 2026-11-21
- 상태: 초안 (Phase 2)
- 관련: `docs/prd/prd.md`, ADR-0001, ADR-0002, 스펙 `storage.md`

## 1. 구조

```
cli → reader → summary
cli → text
```

- `reader`만 파일을 연다 (NFR-01: 읽기 전용).
- `summary`는 입출력이 없는 순수 함수.
- 출력 문구는 `text`에만 둔다.

## 2. 의존 규칙

1. `summary`는 `reader`의 `Sample`만 import한다.
2. `cli` 밖에서는 `print`를 쓰지 않는다.

## 3. 측정 값 표 (현장 기기)

| 항목 | 값 | 비고 |
| --- | --- | --- |
"""]
for i in range(1, 290):
    arch.append(f"| 측정 {i:03d} | [가정] | 현장 시험 FLD-01에서 잰다 |\n")
arch.append("\n## 4. 미정 사항\n\n- 여러 화분 지원은 나중 (PRD §3)\n")
f("docs/spec/architecture.md", "".join(arch))
f("docs/spec/storage.md", """
# 저장 형식 스펙

- 작성일: 2026-11-22
- 상태: 초안 (Phase 2)
- 관련: ADR-0002, REQ-01

## 형식

- UTF-8 CSV, 머리글 `time,moisture`.
- `moisture`는 0~100 정수 (퍼센트).
- 잘못된 줄은 [미정] 건너뛸지 멈출지 P2-06b에서 정한다.
""")
f("docs/spec/README.md", "# 스펙\n\n- [architecture.md](architecture.md)\n- [storage.md](storage.md)\n")
f("docs/adr/0001-python-stdlib.md", """
# ADR-0001: Python 표준 라이브러리만 쓴다

- 상태: 채택 (2026-11-20 사용자 결정)
- 날짜: 2026-11-20

## 맥락
설치를 쉽게 하려고 외부 패키지를 쓰지 않는다.

## 결정
Python 3.12+, 표준 라이브러리만. 테스트 도구 pytest는 개발 때만.
""")
f("docs/adr/0002-csv-only.md", """
# ADR-0002: 입력은 CSV만

- 상태: 승인됨 (2026-11-21)
- 날짜: 2026-11-21

## 맥락
센서가 CSV만 내보낸다.

## 결정
CSV만 읽는다. JSON은 나중에 필요하면 새 ADR로.
""")
f("docs/tasks/README.md", "# 작업\n\n- [phase1.md](phase1.md), [phase2.md](phase2.md), [phase-field.md](phase-field.md)\n")
f("docs/tasks/phase1.md", """
# Phase 1 — 뼈대

- 작성일: 2026-11-20
- 규칙: 작업 하나 = `/implement` 한 번

- [x] **P1-01 프로젝트 뼈대와 pytest** (2026-11-20)
- [x] **P1-02 CSV 읽기 `reader`** (2026-11-21)
""")
f("docs/tasks/phase2.md", """
# Phase 2 — 요약과 알림

- 작성일: 2026-11-22
- 근거: `docs/prd/prd.md`, `docs/spec/*.md`, ADR-0001~0002
- 규칙: 작업 하나 = `/implement` 한 번, 작업마다 사용자 확인 후 커밋. 끝난 작업은 제목 줄만 여기 남기고 상세는 `phase2-done.md`에 둔다.
- 크기: S(반나절 이하), M(1~2일), L(3일 이상)

## A. 요약

- [x] **P2-03 `summary` 하루 요약** (2026-11-23)
- [x] **P2-04 출력 문구 `text`** (2026-11-24)
- [x] **P2-05 명령줄 `cli`** (2026-11-25)

## B. 알림과 오류

- [ ] **P2-06a 물 줄 때 알림 줄 (REQ-04)**
  - 완료 조건: 평균이 30% 미만이면 요약 줄 다음에 "물 줄 때입니다" 한 줄을 출력한다. 30% 이상이면 출력하지 않는다. 테스트 2개 (29.9%, 30.0%)
  - 재정비 (P2-05 반영): 문구는 `text.py`에 둔다 (코드 규칙)
  - 의존: P2-05 · 크기: S
- [ ] **P2-06b 잘못된 CSV 줄 처리**
  - 완료 조건: `storage.md`의 [미정]을 정하고, 그대로 구현한다. 잘못된 줄이 있는 파일로 테스트
  - 의존: P2-06a · 크기: S

## F. 현장 피드백 반영 (2026-11-28, `docs/feedback/2026-11-28-fiedocket-test.md`)

- [ ] **P2-F1 평균 소수점 한 자리 고정**
  - 완료 조건: 평균이 정수여도 `40.0%`처럼 소수점 한 자리로 보인다
  - 의존: P2-05 · 크기: S

## 순서 요약
P2-03 → P2-04 → P2-05 → P2-06a → P2-06b → P2-F1. 현장 시험은 `phase-field.md`에서 따로 (Phase 2 완료는 그것을 기다리지 않음).
""")
done = ["""
# Phase 2 끝난 작업 기록

`phase2.md`에서 끝난 작업의 상세(결과, 리뷰, 확인)를 옮겨 둔다.

"""]
for tid, name in [("P2-03", "summary 하루 요약"), ("P2-04", "출력 문구 text"), ("P2-05", "명령줄 cli")]:
    done.append(f"### {tid} {name}\n\n- 결과: 구현과 테스트 통과\n- 리뷰: 지적 2건, 모두 고침\n")
    done.extend(f"- 확인 {i}: 현장 기기 로그 줄 {i}\n" for i in range(1, 110))
    done.append("\n")
f("docs/tasks/phase2-done.md", "".join(done))
f("docs/tasks/phase-field.md", """
# 현장 시험 단계 (필요할 때만)

- 작성일: 2026-11-28
- 규칙: 현장 기기를 쓸 수 있을 때만 한다. Phase 2 완료는 이것을 기다리지 않는다.

- [ ] **FLD-01 현장 기기 측정**
  - 완료 조건: `architecture.md` §3 측정 값 표를 실측값으로 채운다. NFR-02(1만 줄 1초)를 잰다
  - 크기: M
""")
f("docs/tasks/coding-checklist.md", """
# 코드 작성 전 점검표

리뷰에서 배운 것. 작업 시작 전에 해당 항목을 본다.

- 1.1 출력 문구를 `text.py` 밖에 쓰지 않았나 (P2-04 리뷰)
- 1.2 파일을 쓰기 모드로 열지 않았나 (NFR-01)
- 2.1 퍼센트 경계값(30.0)을 테스트했나 (P2-03 리뷰)
""")
f("docs/feedback/2026-11-28-fiedocket-test.md", """
# 현장 시험 피드백 (2026-11-28)

- 평균이 `40%`로 보여 소수점이 있는 날과 자리가 달라 읽기 어렵다 → P2-F1
- 물 줄 때 알림이 있으면 좋겠다 → P2-06a (이미 계획됨)
""")
f("docs/research/sensor-notes.md", "# 센서 조사\n\n센서는 10분마다 한 줄을 남긴다. 30% 아래에서 잎이 처진다는 사용자 관찰 (P2-06a 근거).\n")
f("docs/test-reports/p2-05-cli.md", "# P2-05 확인\n\n- `python -m plantwatch sample.csv` → 측정 3회 … · PASS\n")

# ---- 프로젝트 도구 (.claude)
f(".claude/settings.json", """
{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Write|Edit", "hooks": [ { "type": "command", "command": "python .claude/hooks/guard_secrets.py" } ] }
    ]
  }
}
""")
f(".claude/hooks/guard_secrets.py", '''
"""secrets/ 와 .env 편집을 막는다."""
import json
import sys

p = (json.load(sys.stdin).get("tool_input") or {}).get("file_path", "").replace("\\\\", "/")
if "/secrets/" in "/" + p or p.endswith(".env"):
    sys.stderr.write("비밀 정보 파일은 사용자가 직접 편집하세요")
    sys.exit(2)
''')
f(".claude/skills/prd/SKILL.md", """
---
name: prd
description: Write or update docs/prd/prd.md
---
Interview the user and update `docs/prd/prd.md`. Mark unmeasured values **[가정]**.
""")
f(".claude/skills/implement/SKILL.md", """
---
name: implement
description: Implement one task from docs/tasks/
---
1. Read the task in `docs/tasks/phase2.md` and the checklist `docs/tasks/coding-checklist.md`.
2. Re-plan: apply what earlier tasks changed to this task first.
3. Implement, run `python -m pytest -q`.
4. Review with the code-reviewer agent; the user picks what to fix.
5. Do not mark done before the field device check when the task touches the sensor format.
6. Move the finished task's details to `phase2-done.md`, leave the title line. Commit only when the user asks.
""")
f(".claude/skills/build/SKILL.md", """
---
name: build
description: Build the zip bundle with tools/build.py
---
Run `python tools/build.py` and report the zip size.
""")
f(".claude/agents/code-reviewer.md", """
---
name: code-reviewer
description: Read-only review of plantwatch changes
tools: Read, Grep, Glob
---
Review the diff against the specs. Points specific to this project:
- 기록 파일을 쓰기 모드로 여는 코드 (NFR-01 위반) — 높음
- 출력 문구가 `text.py` 밖에 있음 — 보통
- 퍼센트 경계값(30.0, 0, 100) 테스트 없음 — 보통
- 1만 줄 입력에서 줄마다 파일을 다시 여는 코드 (NFR-02) — 보통
Do not report formatting.
""")
f(".claude/agents/researcher.md", """
---
name: researcher
description: Research sensor datasheets and write notes to docs/research
tools: Read, Write, WebSearch
---
Write findings to `docs/research/`.
""")


def git(root, *args, msg_env=None):
    subprocess.run(["git", "-C", root, *args], check=True, capture_output=True)


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    root = os.path.abspath(argv[1])
    if os.path.exists(root) and os.listdir(root):
        print(f"비어 있지 않은 폴더입니다: {root}")
        return 1
    os.makedirs(root, exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.name", "fixture")
    git(root, "config", "user.email", "fixture@example.com")
    git(root, "config", "core.autocrlf", "false")
    stages = [
        ("P1-01: 프로젝트 뼈대", lambda p: not p.startswith(("src/plantwatch/summary", "src/plantwatch/text", "src/plantwatch/cli", "tests/"))),
        ("P2-03: summary 하루 요약", lambda p: p.startswith(("src/plantwatch/summary", "tests/test_summary"))),
        ("P2-04: 출력 문구", lambda p: p.startswith("src/plantwatch/text")),
        ("P2-05: 명령줄 cli", lambda p: True),
    ]
    written = set()
    for msg, pick in stages:
        for path, text in FILES.items():
            if path in written or not pick(path):
                continue
            full = os.path.join(root, *path.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            written.add(path)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", msg)
    print(f"만듦: {root} (파일 {len(written)}개, 커밋 {len(stages)}개)")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
