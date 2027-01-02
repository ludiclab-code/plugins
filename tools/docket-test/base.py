"""시험이 함께 쓰는 준비: 실행기 부르기, 임시 저장소, 문서 조각."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
DOCKET_SH = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "docket", "scripts", "docket.sh"))
SH = os.environ.get("DOCKET_TEST_SH") or shutil.which("sh")  # 예: DOCKET_TEST_SH=dash
sys.path.insert(0, os.path.dirname(DOCKET_SH))
import docket_format  # noqa: E402  읽는 함수를 바로 확인할 때


STARTED = set()  # 이 시험에서 실행기를 거쳐 부른 명령. Base.setUp이 비운다


def run(args, data=None, env=None, cwd=None):
    """Docket 명령을 부른다. 시험마다 명령의 첫 번째는 실행기(docket.sh)를 거치고, 그다음부터는 실행기가 부르는 스크립트를 바로 부른다.
    Windows에서는 실행기를 띄우는 데 스크립트의 몇 배가 걸린다 (T-078). 훅과 사용법, 실행기에 따라 달라지는 것(cwd나 PATH를 준 것)은
    늘 실행기를 거친다. 바로 부를 때는 시험을 돌리는 Python을 쓰므로, PATH의 Python으로 모두 보려면 DOCKET_TEST_SH=sh를 준다."""
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_PLUGIN_", "CLAUDE_PROJECT"))}
    e.update(env or {})
    mode, command = args[0] if args else "", [SH, DOCKET_SH, *args]
    if mode in ("precheck", "card", "job", "rev", "archive", "time", "relocate") and cwd is None and "PATH" not in (env or {}) and "DOCKET_TEST_SH" not in os.environ:
        if mode in STARTED:
            command = [sys.executable, os.path.join(os.path.dirname(DOCKET_SH), f"docket_{mode}.py"), *args[1:]]
            e["PYTHONIOENCODING"] = "utf-8"  # 실행기가 정하는 값
        STARTED.add(mode)
    r = subprocess.run(command, input=json.dumps(data or {}).encode("utf-8"), capture_output=True, env=e, cwd=cwd, timeout=60)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


def run_without_git(args):
    """PATH에 Git이 없는 것처럼 명령을 부른다. 실행기도 PATH의 프로그램을 쓰므로 스크립트를 바로 부른다."""
    with tempfile.TemporaryDirectory() as empty:
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(DOCKET_SH), f"docket_{args[0]}.py"), *args[1:]], capture_output=True,
                           env={**os.environ, "PATH": empty, "PYTHONIOENCODING": "utf-8"}, timeout=60)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


def git(root, *args):
    subprocess.run(["git", "-C", root, *args], check=True, capture_output=True)


def git_init(root):
    """폴더를 git 저장소로 만들고 있는 파일을 모두 커밋한다."""
    git(root, "init", "-q")
    with open(os.path.join(root, ".git", "config"), "a", encoding="utf-8") as f:  # git을 두 번 덜 부른다
        f.write("[user]\n\temail = t@example.com\n\tname = t\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "init")


class Base(unittest.TestCase):
    def setUp(self):
        STARTED.clear()
        self.tmp = tempfile.mkdtemp()
        self.proj = os.path.join(self.tmp, "proj")
        self.plain = os.path.join(self.tmp, "plain")
        os.makedirs(os.path.join(self.proj, "docs", "log"))
        os.makedirs(self.plain)
        with open(os.path.join(self.proj, "docs", ".docket.json"), "w", encoding="utf-8") as f:
            json.dump({"docket": "1", "paths": {}, "taskPrefix": "T-", "limits": {"docLines": 300}}, f)
        with open(os.path.join(self.proj, "docs", "STATUS.md"), "w", encoding="utf-8") as f:
            f.write("# 현황\n\n- 단계: 개발 단계 1\n- 다음 작업: T-002 할 일 추가\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def hook(self, name, data, root, **env):
        return run(["hook", name], data, {"CLAUDE_PROJECT_DIR": root, **env})

    def commit_hook(self, cmd, **env):
        """Claude Code처럼 훅, 명령, 훅의 차례로 돌리고 뒤의 훅의 결과를 돌려준다. 앞의 훅은 늘 조용해야 한다."""
        env = {"CLAUDE_PLUGIN_DATA": os.path.join(self.tmp, "data"), **env}
        data = {"tool_name": "Bash", "tool_input": {"command": cmd}, "tool_use_id": "toolu_1"}
        self.assertEqual(self.hook("commit-start", data, self.proj, **env), (0, "", ""))
        self.ran = subprocess.run([SH, "-c", cmd], cwd=self.proj, capture_output=True).returncode
        data["hook_event_name"] = "PostToolUseFailure" if self.ran else "PostToolUse"
        return self.hook("doc-missing", data, self.proj, **env)

    def read(self, rel):
        with open(os.path.join(self.proj, rel), encoding="utf-8") as f:
            return f.read()

    def card_cmd(self, *args):
        return run(["card", *args, "--root", self.proj])


def roadmap(*rows):
    """단계 목록 (conventions §6). rows: (단계, 파일 링크 또는 '없음', 상태)"""
    return ("# 로드맵\n\n- 리비전: 1.0   - 상태: 확정\n\n## 단계\n\n| 단계 | 목표 | 완료 기준 | 계획 | 상태 |\n| --- | --- | --- | --- | --- |\n"
            + "".join(f"| {n} | 이름 {n}: 목표 | 된다 | {link if link == '없음' else f'[{link}]({link})'} | {st} |\n" for n, link, st in rows)
            + "\n## 변경 이력 (최근 5줄)\n")


def write(root, files):
    for rel, text in files.items():
        p = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)


def spoil(root, rel):
    """문서를 UTF-8이 아니게 만든다 (cp949로 다시 저장). 바뀌지 않았는지 볼 바이트를 돌려준다."""
    p = os.path.join(root, *rel.split("/"))
    with open(p, encoding="utf-8") as f:
        raw = (f.read() + "\n끝\n").encode("cp949", "replace")
    with open(p, "wb") as f:
        f.write(raw)
    return raw


def tree(root):
    """docs/ 아래 모든 파일의 {경로: 바이트}. 명령이 아무것도 바꾸지 않았는지 볼 때 쓴다."""
    out = {}
    for dp, _, fns in os.walk(os.path.join(root, "docs")):
        for fn in fns:
            with open(os.path.join(dp, fn), "rb") as f:
                out[os.path.relpath(os.path.join(dp, fn), root)] = f.read()
    return out


def card(tid, name, state="대기"):
    return f"# {tid} {name}\n\n- 상태: {state}\n- 목표: a\n- 완료 기준: b\n- 바뀔 파일: c\n"


# 카드의 시안 줄 (conventions §16): (이름, 줄, 시작을 막는지). card와 보드가 같은 답을 내야 한다
MOCKUPS = [
    ("줄 없음", "", False),
    ("없음", "- 시안: 없음\n", False),
    ("필요", "- 시안: 필요\n", True),
    ("이유를 붙인 필요", "- 시안: 필요 (홈, 설정)\n", True),
    ("필요 없음", "- 시안: 필요 없음\n", False),
    ("초안", "- 시안: [home](../../ui/phase-1/home.png) — 초안\n", True),
    ("확정", "- 시안: [home](../../ui/phase-1/home.png) — 확정 (2026-12-24)\n", False),
    ("첫 줄 확정, 둘째 줄 초안", "- 시안: [home](a.png) — 확정 (2026-12-24)\n- 시안: [set](b.png) — 초안\n", True),
    ("화면을 만든 뒤 남은 필요", "- 시안: [home](a.png) — 확정 (2026-12-24)\n- 시안: 필요\n", True),
    ("둘 다 확정", "- 시안: [home](a.png) — 확정 (2026-12-24)\n- 시안: [set](b.html) — 확정 (2026-12-24)\n", False),
    ("값 아래에 들여 쓴 줄", "- 시안:\n  - [home](a.png) — 초안\n  - [set](b.png) — 확정 (2026-12-24)\n", True),
    ("옛 형식", "- 시안: [home](a.png)\n", False),
    ("옛 형식에 붙인 말", "- 시안: [home — 초안](a.png) (참고)\n", False),
    ("한 줄에 링크 둘", "- 시안: [home](a.png) — 초안, [set](b.png) — 확정 (2026-12-24)\n", True),
    ("하이픈", "- 시안: [home](a.png) - 초안\n", True),
    ("상태 뒤의 설명", "- 시안: [home](a.png) — 초안 — 버튼 위치 확인 중\n", True),
    ("알 수 없는 말", "- 시안: [home](a.png) — 홈 화면\n", False),
    ("빈 자리표시", "- 시안: {{필요. [home](a.png) — 초안}}\n", False),
    ("코드 블록 안", "\n```\n- 시안: 필요\n```\n", False),
]

# 아래 표는 docket_format.py와 docket_paths.py(test_cards.py), 보드(test_board.py)가 같은 답을 내야 한다. 작업 ID는 T-001 모양이다
FIELDS = [  # (이름, 카드의 줄, 필드, 값). 값이 None이면 그런 필드가 없다
    ("한 줄", "- 상태: 완료 (확인)\n", "상태", "완료 (확인)"),
    ("전각 콜론", "- 상태： 완료\n", "상태", None),  # 고쳐 쓰는 쪽이 `- 상태:`를 찾는다
    ("콜론 앞의 공백", "- 상태 : 완료\n", "상태", None),
    ("들여 쓴 필드", "  - 상태: 완료\n", "상태", None),
    ("두 번 적음", "- 상태: 대기\n- 상태: 완료\n", "상태", "대기"),
    ("빈 값", "- 선행 작업:\n- 크기: S\n", "선행 작업", ""),
    ("아래에 들여 쓴 줄", "- 선행 작업:\n  - T-008\n\t- T-009\n- 크기: S\n", "선행 작업", "- T-008 - T-009"),
    ("빈 값과 들여 쓴 줄 사이의 빈 줄", "- 선행 작업:\n\n  - T-009\n", "선행 작업", ""),
    ("들여 쓴 줄 사이의 빈 줄", "- 선행 작업:\n  - T-008\n\n  - T-009\n", "선행 작업", "- T-008"),
    ("값 아래의 설명", "- 선행 작업: 없음\n  T-009는 관계없음\n", "선행 작업", "없음"),
    ("값 안의 콜론", "- 근거: a.md: 1절\n", "근거", "a.md: 1절"),
]
STATE_WORDS = [("완료", "완료"), ("막힘(이유)", "막힘"), ("완료 (확인)", "완료"), ("완료, 확인함", "완료,"), ("", "")]  # (값, 낱말)
LIST_LINES = [  # (줄, (ID, 링크, 이름, 상태 낱말) 또는 None)
    ("- [T-001](phase-1/T-001.md) 이름 — 대기", ("T-001", "phase-1/T-001.md", "이름", "대기")),
    ("- [T-001](p/T-001.md) 이름— 대기", ("T-001", "p/T-001.md", "이름", "대기")),
    ("- [T-001](p/T-001.md) 가 — 나 — 대기 (메모)", ("T-001", "p/T-001.md", "가 — 나", "대기")),
    ("- [T-001](p/T-001.md) 이름 — 완료, [일지](a.md)", ("T-001", "p/T-001.md", "이름", "완료")),
    ("- [T-001](p/T-001.md) 이름 - 대기", ("T-001", "p/T-001.md", "이름 - 대기", "")),
    ("- [T-001](p/T-001.md) 이름", ("T-001", "p/T-001.md", "이름", "")),
    ("- [T-01](p/T-01.md) 이름 — 대기", None),
    ("  - [T-001](p/T-001.md) 이름 — 대기", None),
]
BATCH_LINES = [  # (줄, (묶음 ID, [작업 ID], 느린 검증, 상태 낱말) 또는 None)
    ("- 묶음 B1 (T-001, T-002): 빌드 — 대기", ("B1", ["T-001", "T-002"], "빌드", "대기")),
    ("- 묶음 B2 (T-001): 빌드 — 기기 — 완료 (확인)", ("B2", ["T-001"], "빌드 — 기기", "완료")),
    ("- 묶음 B1 (T-001, XT-002, T-003a): 빌드 — 대기", ("B1", ["T-001", "T-003a"], "빌드", "대기")),
    ("- 묶음 B1 (T-001): 빌드", None),  # 상태 없음
    ("- 묶음 B1 T-001: 빌드 — 대기", None),
]
MARKERS = [  # (.docket.json, 기록으로 볼 문서, 기록이 아닌 문서, 맞는 작업 ID, 아닌 ID, 묶음 검증을 권하는 수, 명령이 멈추는 값)
    ({}, [], ["docs/a.md"], "T-001a", "T-01", 5, []),
    ({"paths": {"records": ["docs/old*", "./docs/x/", "docs\\y.md", "docs/[!a]?.md"]}}, ["docs/old/a/b.md", "docs/x/a.md", "docs/y.md", "docs/b1.md"],
     ["docs/a1.md", "docs/new.md"], "T-001", "P-001", 5, []),  # *는 폴더도 넘는다
    ({"paths": {"records": ["old-notes", "docs/x//", "docs/[가]"]}}, ["old-notes/a.md", "old-notes/b/c.md", "docs/x/a.md", "docs/[가]/a.md"],
     ["old-notes.md", "old-notes2/a.md", "my/old-notes/a.md", "docs/가/a.md"], "T-001", "", 5, []),  # 폴더 값은 끝의 /가 없어도 폴더다
    ({"paths": {"records": ["notes/*.md", "log?/"]}}, ["notes/a.md", "notes/b/c.md"], ["notes/a.py", "notes.md", "my/notes/a.md", "log1/a.md"], "T-001", "", 5, []),
    ({"paths": {"records": ["*", "./**", "**/*", "*/", "old/*"]}}, ["old/a.md"], ["src/a.py", "docs/a.md", "a.md"], "T-001", "", 5, []),  # 모든 파일이 맞는 값은 쓰지 않는다
    ({"paths": {"records": "docs/a.md"}}, ["docs/a.md"], ["docs/a.md.md"], "T-001", "", 5, []),
    ({"limits": {"pendingVerify": 0}}, [], [], "T-001", "", 0, []),
    ({"limits": {"pendingVerify": "7"}}, [], [], "T-001", "", 7, []),
    ({"limits": {"pendingVerify": "많이"}}, [], [], "T-001", "", 5, []),
    ({"taskPrefix": "A+"}, [], [], "A+001", "AA001", 5, []),
    ({"taskPattern": r"(?:P\d+|TRK)-\d+"}, [], [], "P3-16", "T-001", 5, []),
    ({"taskPattern": r"(P\d+|TRK)-\d+"}, [], [], "T-001", "P3-16", 5, ["taskPattern"]),  # 번호 묶음
    ({"taskPattern": r"(?i)p-\d+"}, [], [], "T-001", "P-1", 5, ["taskPattern"]),
    ({"taskPattern": "P-(?:[0-9]", "taskPrefix": "Q-"}, [], [], "Q-001", "T-001", 5, ["taskPattern"]),
    ({"taskPattern": "P-[0-9"}, [], [], "T-001", "P-1", 5, ["taskPattern"]),  # 닫지 않은 대괄호: 뒤에 붙이는 식의 괄호가 닫아 버린다
    ({"taskPattern": "P-[]"}, [], [], "T-001", "P-", 5, ["taskPattern"]),  # JS에서는 빈 묶음이다
    ({"taskPattern": "P-[^]"}, [], [], "T-001", "P-1", 5, ["taskPattern"]),
    ({"taskPattern": "P-[[]\\d"}, [], [], "P-[1", "T-001", 5, []),
    ({"taskPattern": "P-1)|(?:Q-1"}, [], [], "T-001", "Q-1", 5, ["taskPattern"]),
    ({"taskPattern": 7}, [], [], "T-001", "7", 5, ["taskPattern"]),
    ({"taskPrefix": 7}, [], [], "T-001", "7001", 5, ["taskPrefix"]),
    ({"paths": {"plan": " ./docs/plan/ ", "log": ".\\docs\\log\\", "archive": "././docs/old", "status": " docs/now.md", "ui": "  ", "records": "docs/a.md"}},
     ["docs/a.md"], ["docs/old/a.md"], "T-001", "", 5, []),  # 폴더 값은 test_folders가 본다
    ({"paths": [], "taskPrefix": {}, "taskPattern": []}, [], ["docs/a.md"], "T-001", "", 5, []),  # 빈 값은 없는 것과 같다
    ({"paths": ["docs"]}, [], ["docs/a.md"], "T-001", "", 5, ["paths"]),
]

PHASE_FILES = [  # (.docket.json의 paths, 단계 파일, 보관한 단계 파일, 단계가 아닌 문서)
    ({"phases": ["docs/plan/*.md"]}, ["docs/plan/first.md", "docs/plan/second.md"], ["docs/archive/plan/zero.md"],
     ["docs/plan/roadmap.md", "docs/plan/backlog.md", "docs/plan/debt.md", "docs/plan/README.md", "docs/plan/first/T-001.md", "docs/archive/plan/README.md", "docs/archive/plan/debt.md", "docs/archive/decisions/0001-a.md",
      "docs/archive/feedback/FB-001.md", "docs/archive/changelog/plan-debt.changelog.md"]),
    ({"plan": "docs/tasks/", "phases": ["docs/tasks/*.md"]}, ["docs/tasks/first.md"], ["docs/archive/plan/one.md", "docs/archive/tasks/zero.md"],
     ["docs/tasks/roadmap.md", "docs/tasks/README.md", "docs/archive/decisions/0001-a.md"]),
    ({"phases": ["docs/steps/*.md"]}, ["docs/steps/first.md"], [], ["docs/steps/README.md", "docs/plan/README.md"]),  # 계획 폴더가 아니어도 같다
    ({"phases": ["docs/steps/a/README.md"]}, ["docs/steps/a/README.md"], [], ["docs/steps/b/README.md", "docs/archive/decisions/README.md"]),  # 이름을 바로 적었으면 단계다
    ({"phases": ["docs/plan/*.md", "docs/track/README.md"]}, ["docs/plan/first.md", "docs/track/README.md"], ["docs/archive/track/README.md"], ["docs/plan/README.md", "docs/archive/decisions/README.md"]),
    ({"phases": ["docs/tasks/step*.md"]}, ["docs/tasks/step1.md"], ["docs/archive/tasks/step0.md"], ["docs/plan/roadmap.md", "docs/tasks/first.md", "docs/archive/decisions/0001-a.md"]),
    ({"phases": ["docs/plan/*.md"], "records": ["docs/plan/old*"]}, ["docs/plan/first.md"], [], ["docs/plan/old1.md", "docs/plan/roadmap.md"]),
    ({"phases": ["docs/plan/phase-*.md", "docs/archive/plan/phase-*.md"]}, ["docs/plan/phase-2.md"], ["docs/archive/plan/phase-1.md"], ["docs/plan/roadmap.md"]),  # 보관 폴더에도 맞는 값
    ({}, ["docs/plan/phase-1.md"], ["docs/archive/old/phase-9.md", "docs/archive/plan/phase-0.md"], ["docs/plan/roadmap.md", "docs/plan/first.md", "docs/archive/plan/first.md"]),
]
TABLE_ROWS = [  # (표의 줄, 칸). `\\|`가 아닌 `|`는 줄 안의 코드에 있어도 칸을 나눈다 (GitHub와 같음)
    ("| 1 | 가 | 완료 |", ["1", "가", "완료"]),
    ("| 1 | `a|b` 가 | 완료 |", ["1", "`a", "b` 가", "완료"]),
    ("| 1 | `a\\|b` 가 | 완료 |", ["1", "`a|b` 가", "완료"]),
    ("| 1 | a \\| b |  |", ["1", "a | b", ""]),
    ("| 1 | a|b | 완료", ["1", "a", "b", "완료"]),  # 줄 끝의 `|`가 없어도 된다
    ("| 1 | 가 |  ", ["1", "가"]),
]
DOC_STATES = [  # (문서의 글, 머리말의 상태 또는 None)
    ("# 단계 2\n\n- 리비전: 1.0   - 상태: 초안   - 최근 개정: 2026-01-01\n", "초안"),
    ("# 단계 2\n\n- 리비전: 1.0   - 상태: 확정\n", "확정"),
    ("# 단계 2\r\n\r\n- 상태: 검토됨\r\n", "검토됨"),
    ("# ADR-0001 가\n\n- 상태: 대체됨 → ADR-0002\n", "대체됨 → ADR-0002"),
    ("# 단계 2\n\n목표를 적는다.\n", None),
    ("# 단계 2\n\n### T-020 옛 작업\n\n- 상태: 완료\n", None),  # 옛 형식 작업의 상태다
    ("# 단계 2\n\n\n\n\n\n\n\n- 상태: 초안\n", None),  # 앞의 여덟 줄에 없다
]

NEXT_PHASES = [  # (이름, 단계 1의 문서 상태와 카드 상태들, 단계 2의 것, 방금 바꾼 카드의 단계, 다음 작업). 카드는 T-101…, T-201…이고, `대기 ← ID`로 적은 것만 그 작업을 기다린다
    ("다음 단계가 초안", ("확정", ["완료"]), ("초안", ["대기"]), 1, None),
    ("다음 단계가 검토됨", ("확정", ["완료"]), ("검토됨", ["대기"]), 1, None),
    ("다음 단계가 확정", ("확정", ["완료"]), ("확정", ["대기"]), 1, "T-201"),
    ("다음 단계의 머리말에 상태가 없음", ("확정", ["완료"]), (None, ["대기"]), 1, "T-201"),
    ("지금 단계에 카드가 남음", ("확정", ["완료", "대기"]), ("초안", ["대기"]), 1, "T-102"),
    ("초안인 단계에서 카드를 끝냄", ("확정", ["완료"]), ("초안", ["완료", "대기"]), 2, "T-202"),
    ("초안인 단계에서 검증을 미룸", ("확정", ["완료"]), ("초안", ["검증대기", "대기"]), 2, "T-202"),
    ("초안인 단계에서 막힘", ("확정", ["완료"]), ("초안", ["막힘(이유)", "대기"]), 2, "T-202"),
    ("지금 단계에 검증대기만 남음", ("확정", ["완료", "검증대기"]), ("확정", ["대기"]), 1, "T-201"),
    ("지금 단계에 기다리는 카드만 남음", ("확정", ["대기 ← T-201"]), ("확정", ["대기", "대기"]), 1, "T-201"),
    ("검증대기만 남고 다음 단계가 초안", ("확정", ["검증대기"]), ("초안", ["대기"]), 1, None),
]


def next_phase_files(one, two):
    """NEXT_PHASES의 저장소. STATUS와 로드맵은 없다."""
    out = {}
    for n, (state, cards) in enumerate((one, two), 1):
        path = f"docs/plan/phase-{n}"
        out[path + ".md"] = f"# 단계 {n}: 이름{n}\n\n" + (f"- 리비전: 0.1   - 상태: {state}\n\n" if state else "")
        for i, st in enumerate(cards, 1):
            tid, (st, _, need) = f"T-{n}0{i}", st.partition(" ← ")
            out[path + ".md"] += f"- [{tid}](phase-{n}/{tid}.md) 이름 — {st.split('(')[0]}\n"
            out[f"{path}/{tid}.md"] = f"# {tid} 이름\n\n- 상태: {st}\n- 선행 작업: {need or '없음'}\n"
    return out


def next_cases():
    """T-001이 T-009를 기다리는 어긋난 저장소들: [(이름, {문서: 글}, T-001이 기다리는 작업)]. 기다리면 다음 작업은 T-002다."""
    def c(tid, state, more=""):
        return f"# {tid} 이름\n\n- 상태: {state}\n{more}"

    def line(tid, n=1, state="대기"):
        return f"- [{tid}](phase-{n}/{tid}.md) 이름 — {state}\n"
    p1, p2 = "docs/plan/phase-1", "docs/plan/phase-2"
    two = {p1 + "/T-001.md": c("T-001", "대기", "- 선행 작업: T-009\n"), p1 + "/T-002.md": c("T-002", "대기")}
    head = PHASE_HEAD + line("T-001") + line("T-002")
    both = {**two, p1 + ".md": head + line("T-009"), p2 + ".md": PHASE_HEAD + line("T-009", 2)}
    out = [(f"두 단계에 같은 ID ({a}, {b})", {**both, p1 + "/T-009.md": c("T-009", a), p2 + "/T-009.md": c("T-009", b)}, wait)
           for a, b, wait in (("완료", "막힘", ["T-009"]), ("막힘", "완료", []))]
    for st, wait in (("막힘(이유)", ["T-005"]), ("완료", [])):
        out.append((f"합쳐진 ID의 목록 줄이 남음 ({st})", {**two, p1 + ".md": head + line("T-009") + line("T-005", 1, st[:2]),
                                                   p1 + "/T-005.md": c("T-005", st, "- 합친 작업: T-009\n")}, wait))
    for mark, st, wait in ((" ", "완료", []), ("x", "막힘(이유)", ["T-009"])):
        for more in ("", line("T-009", 1, st[:2])):
            out.append((f"체크박스 [{mark}]와 카드 파일 ({st}{', 목록 줄도' if more else ''})",
                        {**two, p1 + ".md": head + f"- [{mark}] **T-009 옛 작업**\n" + more, p1 + "/T-009.md": c("T-009", st)}, wait))
    out.append(("선행 작업 값과 들여 쓴 줄 사이의 빈 줄", {p1 + ".md": head + line("T-009"), p1 + "/T-001.md": c("T-001", "대기", "- 선행 작업:\n\n  - T-009\n"),
                                             p1 + "/T-002.md": c("T-002", "대기"), p1 + "/T-009.md": c("T-009", "막힘(이유)")}, []))
    out.append(("상태 뒤 쉼표", {**two, p1 + ".md": head + line("T-009"), p1 + "/T-009.md": c("T-009", "완료, 확인함")}, []))
    out.append(("알 수 없는 상태", {**two, p1 + ".md": PHASE_HEAD + line("T-009") + line("T-001") + line("T-002"), p1 + "/T-009.md": c("T-009", "대기, 곧")}, ["T-009"]))
    out.append(("상태 없는 목록 줄", {**two, p1 + ".md": PHASE_HEAD + "- [T-009](phase-1/T-009.md) 이름 - 대기\n" + line("T-001") + line("T-002"), p1 + "/T-009.md": c("T-009", "대기")}, ["T-009"]))
    out.append(("기다릴 카드 파일이 없음", {**two, p1 + ".md": PHASE_HEAD + line("T-009") + line("T-001") + line("T-002")}, ["T-009"]))
    return out


PHASE_HEAD = "# 단계 1\n\n- 리비전: 1.0   - 상태: 확정\n\n## 작업\n\n"

# 단계 문서 이름에 맞지만 기록 전용인 파일이 있는 저장소. 그 안의 T-001은 열린 작업이 아니라서 T-002 다음은 T-003이다
WITH_RECORD = {
    "docs/.docket.json": json.dumps({"paths": {"phases": ["docs/plan/phase*.md"], "records": ["docs/plan/phase*-done.md"]}}),
    "docs/plan/phase-1-done.md": "# 옛 단계 기록\n\n- [ ] **T-001 옛 작업**\n",
    "docs/plan/phase-2.md": PHASE_HEAD + "- [T-002](phase-2/T-002.md) 이름 — 진행\n- [T-003](phase-2/T-003.md) 이름 — 대기\n",
    "docs/plan/phase-2/T-002.md": card("T-002", "이름", "진행"),
    "docs/plan/phase-2/T-003.md": card("T-003", "이름") + "- 선행 작업: T-001, T-002\n",
    "docs/STATUS.md": "# 현황\n\n- 단계: 개발 단계 2 (phase-2.md)\n- 진행 중: T-002 (진행)\n- 다음 작업: T-002 이름\n",
}


class AdoptedBase(Base):
    """adopt로 연결한 저장소: 문서 위치와 작업 ID가 기본과 다르다 (conventions §2)."""

    MARKER = {
        "docket": "1",
        "paths": {
            "prd": "docs/prd/prd.md", "decisions": "docs/adr/", "plan": "docs/tasks/",
            "phases": ["docs/tasks/phase*.md"],
            "records": ["docs/tasks/phase*-done.md", "docs/research/"],
        },
        "taskPrefix": "P",
        "taskPattern": r"(?:P\d+|TRK)-[A-Z]?\d+[a-z0-9]*",
        "limits": {"docLines": 300},
    }

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.proj, "docs", ".docket.json"), "w", encoding="utf-8") as f:
            json.dump(self.MARKER, f)
        self.files = {
            "docs/STATUS.md": "# 현황\n\n- 다음 작업: P2-07a\n",
            "docs/prd/prd.md": "# PRD\n\n- 리비전: 1.0   - 상태: 확정 (적용 전부터 씀)\n\n| REQ-001 | 켜기 |\n",
            "docs/adr/0001-board.md": "# ADR-0001: 보드\n\n- 상태: 채택 (2026-12-01 사용자 결정)\n",
            "docs/tasks/phase2.md": (
                "# 단계 2\n\n- 리비전: 1.0   - 상태: 확정\n\n"
                "- [x] **P2-06 끝난 일** (2026-12-01)\n- [ ] **P2-07a 열린 일**\n  - 완료 조건: 된다\n\n"
                "- [P2-08](phase2/P2-08.md) 새 카드 — 대기\n\n"
                "다음: P2-07a, TRK-01, REQ-001, ADR-0001\n"
            ),
            "docs/tasks/roadmap.md": roadmap(("2", "phase2.md", "진행"), ("현장", "phase-track.md", "보류 (차가 있을 때)")),
            "docs/tasks/phase2/P2-08.md": "# P2-08 새 카드\n\n- 상태: 대기\n- 목표: 한다\n- 완료 기준: 된다\n- 바뀔 파일: `a.c`\n",
            "docs/tasks/phase-track.md": "# 현장\n\n- 리비전: 1.0   - 상태: 초안\n\n- [ ] **TRK-01 현장 확인**\n",
            "docs/tasks/phase2-done.md": "끝난 일 기록 (머리말 없음)\n" + "줄\n" * 400 + "P2-01 옛 작업\n",
            "docs/research/notes.md": "머리말 없는 조사 노트 P9-99\n",
        }
        write(self.proj, self.files)


class CardBase(Base):
    """카드 네 개와 STATUS가 있는 저장소."""

    def setUp(self):
        super().setUp()
        write(self.proj, {
            "docs/plan/roadmap.md": roadmap(("1", "phase-1.md", "진행")),
            "docs/plan/phase-1.md": PHASE_HEAD + "- [T-001](phase-1/T-001.md) 뼈대 — 완료\n"
                                    "- [T-002](phase-1/T-002.md) 할 일 — 추가 — 대기\n"
                                    "- [T-003](phase-1/T-003.md) 지우기 — 대기\n"
                                    "- [T-004](phase-1/T-004.md) 목록 — 대기\n",
            "docs/plan/phase-1/T-001.md": card("T-001", "뼈대", "완료"),
            "docs/plan/phase-1/T-002.md": card("T-002", "할 일 — 추가") + "- 선행 작업: T-001\n",
            "docs/plan/phase-1/T-003.md": card("T-003", "지우기") + "- 선행 작업: T-002\n",
            "docs/plan/phase-1/T-004.md": card("T-004", "목록") + "- 선행 작업: 없음\n",
            "docs/STATUS.md": "# 현황\n\n- 단계: 개발 단계 1\n- 진행 중: 없음\n- 다음 작업: T-002 할 일 — 추가 (/docket:next)\n\n"
                              "## 최근 작업\n\n| 작업 | 요약 | 일지 |\n| --- | --- | --- |\n\n## 막힌 것\n\n- 없음\n\n## 위험\n\n- 없음\n",
        })


def board_page():
    with open(os.path.join(HERE, "..", "..", "plugins", "docket", "board", "index.html"), encoding="utf-8") as f:
        return f.read()


class BoardFiles(unittest.TestCase):
    """실제 화면을 띄우는 시험이 함께 쓰는 연습 저장소."""
    BOARD = os.path.join(HERE, "..", "..", "plugins", "docket", "board", "index.html")

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="docket-view-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        cards = {1: [("T-001", "완료")], 2: [(f"T-{n:03}", "완료") for n in range(2, 19)] + [("T-019", "진행"), ("T-020", "대기")]}
        docs = {"docs/.docket.json": "{}",
                "docs/STATUS.md": "# 현황\n\n- 단계: 단계 2\n- 진행 중: T-019 (진행)\n- 다음 작업: T-020 이름\n\n## 위험\n\n- 하나\n",
                "docs/plan/roadmap.md": "# 로드맵\n\n## 단계\n\n| 단계 | 목표 | 완료 기준 | 계획 | 상태 |\n| --- | --- | --- | --- | --- |\n"
                                        "| 1 | 처음: 돈다 | 보인다 | [phase-1.md](../archive/plan/phase-1.md) | 완료 |\n"
                                        "| 2 | 지금: 잇는다 | 보인다 | [phase-2.md](phase-2.md) | 진행 |\n| 3 | 다음: 늘린다 | 보인다 | 없음 | 대기 |\n",
                "docs/log/2026-12.md": "# 일지\n\n## T-001 이름 — 2026-12-01\n\n- 한 일: 만듦\n\n## 문서 개정 — 2026-12-02\n\n- 고친 것: 하나\n",
                "src/a.py": "x = 1\n"}
        for n, l in cards.items():
            at = f"docs/{'archive/' if n == 1 else ''}plan/phase-{n}"
            docs[at + ".md"] = f"# 단계 {n}\n\n- 상태: 확정\n\n## 작업\n\n" + "".join(f"- [{i}](phase-{n}/{i}.md) 이름 {i} — {s}\n" for i, s in l)
            for i, s in l:
                docs[f"{at}/{i}.md"] = (f"# {i} 이름 {i}\n\n- 상태: {s}\n- 종류: 기능\n- 목표: 목표 {i}\n- 선행 작업: 없음\n- 완료 기준: 보인다\n"
                                        + ("- 시안: [home](../../ui/phase-2/home.png) — 확정\n" if i == "T-020" else ""))
        self.repo = self.files("repo", docs)
        picture = Path(self.repo, "docs/ui/phase-2/home.png")
        picture.parent.mkdir(parents=True)
        picture.write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="))
        git_init(self.repo)
        self.files("repo", {"src/a.py": "x = 1\ny = 2\n", "src/b.py": "z = 3\n"})  # 진행 카드에 보일 바뀐 파일 2개

    def files(self, name, files):
        root = os.path.join(self.tmp, name)
        write(root, files)
        return root
