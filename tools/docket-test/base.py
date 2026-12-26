"""시험이 함께 쓰는 준비: 실행기 부르기, 임시 저장소, 문서 조각."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DOCKET_SH = os.path.normpath(os.path.join(HERE, "..", "..", "plugins", "docket", "scripts", "docket.sh"))
SH = os.environ.get("DOCKET_TEST_SH") or shutil.which("sh")  # 예: DOCKET_TEST_SH=dash
sys.path.insert(0, os.path.dirname(DOCKET_SH))
import docket_format  # noqa: E402  읽는 함수를 바로 확인할 때


def run(args, data=None, env=None, cwd=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_PLUGIN_", "CLAUDE_PROJECT"))}
    e.update(env or {})
    r = subprocess.run([SH, DOCKET_SH, *args], input=json.dumps(data or {}).encode("utf-8"),
                       capture_output=True, env=e, cwd=cwd, timeout=60)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


def git(root, *args):
    subprocess.run(["git", "-C", root, *args], check=True, capture_output=True)


def git_init(root):
    """폴더를 git 저장소로 만들고 있는 파일을 모두 커밋한다."""
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "t")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "init")


class Base(unittest.TestCase):
    def setUp(self):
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

PHASE_HEAD = "# 단계 1\n\n- 리비전: 1.0   - 상태: 확정\n\n## 작업\n\n"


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
