"""작업에 걸린 시간과 그것이 어디에 들었는지 (conventions §6). docket_card.py가 상태를 바꿀 때 부르고, 모아 보는 명령이기도 하다.

사용법: sh <plugin>/scripts/docket.sh time [단계 번호나 트랙 이름] [--root 저장소]      카드의 시간을 종류별로 모아 보임 (단계를 주지 않으면 보관하지 않은 단계 모두)
        sh <plugin>/scripts/docket.sh time <문서개정|구조점검|묶음검증|단계정리> [--root 저장소]   지금 하는 특수 작업에 그때까지 걸린 시간

파일은 바꾸지 않는다. card가 카드 파일의 `- 상태:` 줄 아래에 적는 것:
  - 시작: 2026-12-23 21:50          처음 진행이 된 때
  - 다시 시작: 2026-12-24 09:10     막힘이나 완료 뒤에 다시 진행이 된 때 (끝나면 지움)
  - 멈춘 때: 2026-12-23 22:10       막힘이나 대기가 된 때 (다시 시작하면 `쉰 때`로 옮김)
  - 끝: 2026-12-23 22:43            완료나 검증대기가 된 때
  - 걸린 시간: 41분 (답 기다림 12분, 잠든 시간 3시간 제외)
  - 시간 나눔: 전체 시험 7분(2번), 일부 시험 3분(5번), 리뷰 4분, 생각하고 쓰기 27분      합은 걸린 시간과 같다
  - 쉰 때: 2026-12-23 22:10 ~ 2026-12-24 09:10     진행이 아니었던 구간. 여럿이면 쉼표로 잇는다
이 PC의 Claude Code 대화 기록에서 Claude가 일한 구간만 더한다. 사용자의 말이나 고른 답을 기다린 구간과 대화가 없던 구간은 뺀다. 권한 승인을
기다린 시간은 기록으로 가릴 수 없어 들어간다. 명령의 시간 제한을 훨씬 넘긴 구간은 PC가 잠든 것으로 보고 제한까지만 센다. 구간은 그것을 끝낸 일의
종류로 세고, 동시에 한 일은 한 번만 센다. 시험과 빌드는 tech-stack.md의 명령 표로 가린다. 대화 기록을 찾지 못하면 시작부터 끝까지를 그대로 적고
`(답 기다림 포함)`이라고 쓴다. 어림값이다. 카드에는 종류, 시간, 횟수만 적고 명령의 글은 적지 않는다.
종료 코드 (명령으로 부를 때) 0 = 보임, 1 = 알 수 없음, 2 = Docket 저장소가 아님 또는 사용법 오류. 표준 라이브러리만 쓴다.
"""
import glob
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docket_format import DONE_STATES, JOBS, RUN, card_field, command_rows, plain_lines, split_run  # noqa: E402
from docket_files import NotUtf8, doc_files, open_repo, read_text, stop_not_utf8, take_root  # noqa: E402

USAGE = "사용법: docket.sh time [단계 번호나 트랙 이름 | 문서개정 | 구조점검 | 묶음검증 | 단계정리] [--root 폴더]"
FORMAT = "%Y-%m-%d %H:%M"
FULL, PART, BUILD, REVIEW, OTHER, THINK, WAIT, UNKNOWN = KINDS = (
    "전체 시험", "일부 시험", "빌드", "리뷰", "그 밖의 명령", "생각하고 쓰기", "기다림", "알 수 없음")
STAMPS = ("시작", "다시 시작", "멈춘 때", "끝", "걸린 시간", "시간 나눔", "쉰 때")

# 이보다 훨씬 길면 PC가 잠든 것으로 보는 시간 (초). 명령은 제 시간 제한을 쓴다
LIMITS = {THINK: 1800, "도구": 1800, "명령": 600, "에이전트": 7200, WAIT: 10800}


# 명령의 종류

SHELLS = ("sh", "bash", "zsh", "dash", "powershell", "pwsh", "cmd")
WRAPPERS = ("time", "nice", "env", "sudo", "exec", "nohup", "winpty", "export", "then", "do", "else", "if", "while", "until", "!", "{", "npx", "call", "start")
READERS = ("echo", "printf", "print", "grep", "rg", "cat", "head", "tail", "ls", "git", "sed", "awk", "find", "type", "write-output", "write-host", "select-string", "get-content")
SELECT = re.compile(r"(?i:-run|--(?:test|tests|filter|grep|only|package|case|suite|name|project|target|last-failed|lf|testnamepattern|testpathpattern|gtest_filter)(?:-.*)?)(?:=.*)?$|-[kmtpRLE]$")
SWITCH = re.compile(r"-[a-zA-Z]$|-v+$|--(?:no-.*|verbose|quiet|locked|release|watch|silent|ci|offline|force|all|json|color|nocapture|runInBand|coverage|failfast|bail)$")
PLACE = re.compile(r"config|dir|root|out|report|log|cache", re.I)  # 파일이나 폴더를 값으로 받지만 대상을 좁히지 않는 선택 값
FILE = re.compile(r".*(?:/|::|\.[A-Za-z]{1,4}$)")
CALLS = re.compile(r"\b(?:run|Popen|call|check_call|check_output|system|spawn\w*|exec\w*)\(|\[\s*[\"'][^\"']*[\"']\s*[,\]]")
ONLY_BUILD = re.compile(r"--(?:build-only|compile-only|no-run)$", re.I)  # 시험을 빌드만 하는 선택 값
SCRIPT = re.compile(r"[\w./:~${}-]+\.(?:sh|ps1|py|bat|cmd)$", re.I)
WORD = re.compile(r"[;&|()\n]+|(?:\"[^\"]*\"|'[^']*'|[^\s;&|()\"']|[\"'])+")
SLEEPS = re.compile(r"\b(?:for|while|until)\b.*\b(?:Start-)?[sS]leep\b|(?:^|[;&|\n(]\s*)(?:Start-)?[sS]leep\s+(?:-\w+\s+)?(?:[2-9]\d|\d{3,})|\bWait-(?:Process|Job)\b|\btail\s+-[fF]\b|(?:^|[;&|\n]\s*)wait\b", re.S)


def without_here(text):
    """여기 문서(<<E)의 본문을 뺀 글."""
    return re.sub(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?(?:\n[ \t]*\1(?=\s|$)|\Z)", " \n", text[:200000], flags=re.S)


def simple_commands(text):
    """셸에 준 글을 명령 하나씩의 낱말로 나눈다. 여기 문서(<<E)의 본문, 주석, 출력 돌리기는 뺀다."""
    text = without_here(text)
    text = re.sub(r"[\\`]\r?\n", " ", text)
    text = re.sub(r"^\s*#.*$", "", text, flags=re.M)
    text = re.sub(r"\$\(\s*cygpath(?:\s+-\w+)*\s+[\"']?([^()\"']+)[\"']?\s*\)", r"\1", text)  # "$(cygpath -w /tmp/a.ps1)"
    text = re.sub(r"(?<![\w$])[0-9&]?>>?\s*(?:&\s*\d|[^\s;&|<>]+)", " ", text).replace("\\", "/")[:20000]
    words = [re.sub(r"[\"']", "", w) if w.strip(";&|()\n") else w for w in WORD.findall(text)]
    out = [[]]
    for w in words:
        if not w.strip(";&|()\n") and w:
            out.append([])
        elif w:
            out[-1].append(w)
    known, done = {}, []
    for c in out:  # R='powershell -File'; $R a.ps1
        for w in c:
            m = re.fullmatch(r"(\w+)=(.+)", w, re.S)
            if not m:
                break
            known[m.group(1)] = m.group(2).split()
        c = unwrap(c)
        m = c and re.fullmatch(r"\$\{?(\w+)\}?", c[0])
        c = unwrap([*known[m.group(1)], *c[1:]]) if m and known.get(m.group(1)) else c
        if c:
            done.append(c)
    return done


def unwrap(words):
    """앞에 붙은 환경 변수, timeout, npx 같은 것을 떼고, 같은 프로그램을 부르는 다른 글을 하나로 맞춘다."""
    words = [w[2:] if w.startswith("./") else w for w in words]
    while words:
        w = words[0].lower()
        if re.match(r"\$?[A-Za-z_][\w:]*=", words[0]) or w in WRAPPERS:
            words = words[1:]
        elif w == "timeout":
            words = words[1:]
            while words and (words[0].startswith("-") or re.fullmatch(r"[\d.]+[smh]?", words[0])):
                words = words[1:]
        elif w in ("uv", "poetry", "pipenv", "pnpm", "yarn") and words[1:2] in (["run"], ["exec"]):
            words = words[2:]
        else:
            break
    if not words:
        return []
    first = re.sub(r"\.(?:exe|cmd)$", "", words[0], flags=re.I)
    base = first.rsplit("/", 1)[-1]
    if re.fullmatch(r"python[\d.]*|py", base, re.I):
        words = ["python", *(words[2:] if words[1:2] == ["-3"] else words[1:])]
        if words[1:2] == ["-m"] and len(words) > 2:
            words = words[2:]
    else:
        words = [base if "." not in base else first, *words[1:]]
    if words[0] == "npm" and words[1:2] == ["run"]:
        words = ["npm", *words[2:]]
    return words


def same(a, b):
    """같은 낱말이거나, 한쪽이 다른 쪽의 뒷부분인 경로인지."""
    return a == b or "." in b and (a.endswith("/" + b) or b.endswith("/" + a))


NAMED = re.compile(r"test|spec|check|verif|build|compile|flash|deploy|\bmake|시험|빌드", re.I)
TEST = re.compile(r"테스트|시험(?!용)|\btests?\b", re.I)
MAKE = re.compile(r"빌드|컴파일|굽기|플래시|\b(?:build|compile|flash)", re.I)


def row_kind(what):
    """명령 표의 첫 칸이 말하는 종류. 괄호 안은 밖에 없을 때만 본다."""
    for text in (re.sub(r"\([^()]*\)", " ", what), what):
        if TEST.search(text):
            return PART if re.search(r"일부|하나만|골라|single|subset", text, re.I) else FULL
        if MAKE.search(text):
            return BUILD
    return None


class Rule:
    """명령 표의 명령 하나."""

    def __init__(self, kind, words, loose, narrow=()):
        self.kind, self.loose, self.words = kind, loose, words
        self.base, self.values, self.narrow = [], {}, set(narrow)  # narrow: 표에 "하나만: `--unit`"처럼 따로 적은 선택 값
        for i, w in enumerate(words):
            if w.startswith("-"):
                continue
            if i and words[i - 1].startswith("-") and self.base and i > 1 and not SWITCH.match(words[i - 1]) or i and re.fullmatch(r"-\w", words[i - 1]) and re.fullmatch(r"\d+|auto", w):
                self.values[words[i - 1]] = w
            else:
                self.base.append(w)
        # 이름만으로 시험이나 빌드인지 모르는 명령은 표에 적힌 선택 값도 있어야 같은 명령이다: sim --check
        self.need = set() if any(NAMED.search(w) for w in self.base) else {w for w in words if w.startswith("-")}

    def match(self, words):
        """이 명령이면 종류, 아니면 None. 대상을 좁힌 것(이름이나 파일을 더함)은 일부 시험이다."""
        if not self.base or not (same(words[0], self.base[0]) or words[0].startswith("$") and len(self.base) > 1):
            return None
        if any(w in ("--help", "-h", "--version") for w in words) or not self.need <= {x for w in words for x in (w, w.split("=")[0])}:
            return None
        at, i, extra = 1, 1, False
        while i < len(words):
            w = words[i]
            i += 1
            if w.startswith("-"):
                name = w.split("=")[0]
                if name in self.values and "=" not in w and i < len(words):
                    extra |= at == len(self.base) and bool(SELECT.match(w)) and words[i] != self.values[name]
                    i += 1
                elif at < len(self.base):  # 프로그램의 선택 값: python -X utf8 test.py
                    while i < len(words) and not words[i].startswith("-") and not same(words[i], self.base[at]):
                        i += 1
                elif (SELECT.match(w) or name in self.narrow) and w not in self.words and not (w == "-p" and words[i:i + 1] and words[i].startswith("no:")):
                    extra = True
                elif i < len(words) and not words[i].startswith("-") and (re.fullmatch(r"\d+|auto", words[i]) or (not FILE.match(words[i]) or PLACE.search(w)) and not SWITCH.match(w) and w.startswith("--") and "=" not in w and w != "--"):
                    i += 1
            elif at < len(self.base):
                if not same(w, self.base[at]) and not w.startswith(self.base[at].rstrip("/") + "/"):
                    return None
                extra |= not same(w, self.base[at])  # 표는 `pytest tests`, 부른 것은 `pytest tests/a.py`
                at += 1
            else:
                extra = True
        if at < len(self.base):
            return None
        if self.kind in (FULL, PART) and any(ONLY_BUILD.match(w) for w in words):
            return BUILD
        return PART if self.kind == FULL and extra and not self.loose else self.kind


def npm_scripts(root):
    """저장소 맨 위와 바로 아래 폴더의 package.json에 적힌 명령 {이름: [글]}."""
    out = {}
    for p in [os.path.join(root, "package.json"), *sorted(glob.glob(os.path.join(glob.escape(root), "*", "package.json")))]:
        try:
            with open(p, encoding="utf-8-sig") as f:
                found = json.load(f).get("scripts")
        except (OSError, ValueError, AttributeError):
            continue
        for name, text in found.items() if isinstance(found, dict) else ():
            out.setdefault(name, []).append(str(text))
    return out


def command_rules(text, scripts):
    """기술 스택 문서의 명령 표에서 시험과 빌드 명령만. `npm test`는 그것이 부르는 명령(vitest run)으로도 안다."""
    out = []
    for what, commands in command_rows(text):
        parts = re.split(r"\s+/\s+", what)  # `테스트 / 빌드 / 실행`처럼 여러 일을 한 줄에 적은 것
        for n, c in enumerate(commands):
            kind = row_kind(parts[n] if len(parts) == len(commands) else what if len(parts) == 1 else re.sub(r"[-:_/.]", " ", c))
            if not kind:
                continue
            narrow = [x.split()[0] for x in commands if x.startswith("--")]
            bare = re.sub(r"<[^<>]*>|\[[^\[\]]*\]|\{\{.*?\}\}", " ", c)
            for words in simple_commands(bare):
                if not words[0].startswith("-") and (n == 0 or len(words) > 1) and words[0] not in ("cd", "set"):
                    out.append(Rule(kind, words, bare != c, narrow))
                    for text in scripts.get(words[1], []) if words[0] == "npm" and len(words) == 2 else []:
                        real = simple_commands(text)
                        if len(real) == 1 and real[0][0] != "npm":  # 여러 일을 하는 명령은 어느 것이 시험인지 모른다
                            out.append(Rule(kind, real[0], False))
    return out


class Scripts:
    """대화에서 만든 스크립트의 글. 없으면 지금 있는 파일을 읽는다."""

    def __init__(self, root):
        self.root, self.known, self.kinds = root, {}, {}

    def learn(self, name, given):
        path = str(given.get("file_path") or "").replace("\\", "/")
        key = path.rsplit("/", 1)[-1].lower()
        if name == "Write" and SCRIPT.match(key):
            self.known[key] = path, str(given.get("content") or "")
        elif name == "Edit" and key in self.known and given.get("old_string"):
            self.known[key] = path, self.known[key][1].replace(str(given["old_string"]), str(given.get("new_string") or ""), 1)
        elif name in ("Bash", "PowerShell"):
            for m in re.finditer(r"^([^\n]*)<<-?\s*['\"]?(\w+)['\"]?([^\n]*)\n(.*?)\n[ \t]*\2(?=\s|$)", str(given.get("command") or ""), flags=re.S | re.M):
                to = re.search(r">\s*[\"']?([^\s\"'<>|;&]+)", m.group(1) + " " + m.group(3))
                if to and SCRIPT.search(to.group(1)):
                    path = to.group(1).replace("\\", "/")
                    self.known[path.rsplit("/", 1)[-1].lower()] = path, m.group(4)

    def read(self, path, cwd):
        key = path.rsplit("/", 1)[-1].lower()
        made, body = self.known.get(key, ("", ""))
        if made and made.split("/")[-2:-1] == path.split("/")[-2:-1]:
            return body
        path = re.sub(r"^/([a-zA-Z])/", r"\1:/", path) if os.name == "nt" else path
        for base in (cwd, self.root):
            p = os.path.join(base or self.root, path)
            try:
                if os.path.isfile(p) and os.path.getsize(p) < 300000:
                    with open(p, encoding="utf-8", errors="replace") as f:
                        return f.read()
            except (OSError, ValueError):
                continue
        return body  # 폴더 이름이 달라도 파일이 없으면 대화에서 만든 그 이름의 것으로 본다 ($S/a.sh와 /tmp/a.sh)


def command_kind(text, rules, scripts, cwd, depth=0):
    """(종류 또는 None, 가린 명령의 글). 명령이 여럿이면 전체 시험, 일부 시험, 빌드의 순서로 하나를 고른다."""
    best = (None, "")

    def take(kind, words):
        nonlocal best
        if kind and (best[0] is None or KINDS.index(kind) < KINDS.index(best[0])):
            best = kind, " ".join(words)
    for words in simple_commands(text):
        if words[0].lower() in READERS:
            continue
        hit = next((k for k in (r.match(words) for r in rules) if k), None)
        if hit:
            take(hit, words)
            continue
        if words[0].lower() in SHELLS:
            at = next((i for i, w in enumerate(words) if re.fullmatch(r"-l?c|-command|/c", w, re.I)), None)
            if at is not None and depth < 3:
                take(*(lambda k, c: (k, c.split(" ")))(*command_kind(" ".join(words[at + 1:]), rules, scripts, cwd, depth + 1)))
                continue
        run = next((w for w in words[:1] + [w for w in words[1:] if not w.startswith("-")][:2 if words[0].lower() in SHELLS else 1] if SCRIPT.match(w)), None)
        if run and depth < 3 and (run == words[0] or words[0].lower() in SHELLS or words[0] == "python"):
            body = scripts.read(run, cwd)
            if (body, depth) not in scripts.kinds:
                scripts.kinds[body, depth] = script_kind(run, body, rules, scripts, cwd, depth + 1)
            take(scripts.kinds[body, depth], words)
    return best


def script_kind(name, body, rules, scripts, cwd, depth):
    """스크립트 안에서 부르는 명령의 종류. 목록으로 적은 명령(["pytest", "-q"])도 본다. Python은 명령을 부르는 줄만 본다."""
    python = name.lower().endswith(".py")
    kinds = [command_kind(body, rules, scripts, cwd, depth)[0]] if body and not python else []
    heads = {os.path.basename(w).lower() for r in rules for w in r.base[:2]} | {"python", "python3", "py", "npx"}
    for line in body.split("\n"):
        line = line.strip()
        if python and not CALLS.search(line) or len(line) > 2000 or line.startswith(("#", "//", "::")) or re.match(r"(?:echo|print|printf|Write-\w+)\b", line, re.I):
            continue
        words = [w.replace("\\", "/") for w in re.split(r"[\s\[\]\"',()`]+", line) if w]
        for i in range(len(words)):
            if os.path.splitext(words[i].rsplit("/", 1)[-1].lower())[0] not in heads and words[i].rsplit("/", 1)[-1].lower() not in heads:
                continue
            stop = next((n for n in range(i, len(words)) if re.match(r"\d?>|[|;&]", words[n])), len(words))
            tail = unwrap(words[i:stop])
            for r in rules if tail else []:
                if r.base and same(tail[0], r.base[0]):
                    kinds.append(r.match(tail))
                elif len(r.base) > 1 and "." in r.base[1] and same(tail[0], r.base[1]):  # [sys.executable, "tools/test.py"]
                    kinds.append(r.match([r.base[0], *tail]))
    return min((k for k in kinds if k), key=KINDS.index, default=None)


# 대화 기록

def _stamp(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def _transcripts(root):
    base = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects")
    dirs = {os.path.join(base, re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(root)))}
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if sid and re.fullmatch(r"[\w-]+", sid):
        dirs.update(os.path.dirname(p) for p in glob.glob(os.path.join(base, "*", sid + ".jsonl")))
    return [p for d in dirs for p in glob.glob(os.path.join(glob.escape(d), "*.jsonl"))]


class Use:
    """도구를 한 번 쓴 것."""

    def __init__(self, at, name, given):
        self.at, self.name, self.given, self.end, self.kind, self.text = at, name, given, None, OTHER, ""
        self.back = bool(given.get("run_in_background"))

    def limit(self):
        if self.name in ("Bash", "PowerShell") and not self.back:
            t = self.given.get("timeout")
            return t / 1000 if isinstance(t, (int, float)) and t > 0 else LIMITS["명령"]
        return LIMITS[WAIT] if self.back else LIMITS["에이전트"] if self.name in ("Agent", "Task", "Workflow") else LIMITS["도구"]


class Talk:
    """대화 하나: 일한 구간 [(시작, 끝, 종류)], 잠든 것으로 보이는 구간, 쓴 도구 {id: Use}, 나온 작업 ID."""

    def __init__(self, root, rules):
        self.rules, self.scripts = rules, Scripts(root)
        self.spans, self.slept, self.uses, self.ids, self.running = [], [], {}, set(), {}
        self.prev, self.asked, self.odd = None, set(), 0  # odd: 알아보지 못한 줄

    def start_use(self, at, block, cwd):
        name, given = block.get("name"), block.get("input") if isinstance(block.get("input"), dict) else {}
        use = self.uses[block.get("id")] = Use(at, name, given)
        self.scripts.learn(name, given)
        if name in ("AskUserQuestion", "ExitPlanMode"):
            self.asked.add(block.get("id"))
        elif name in ("Agent", "Task"):
            use.kind = REVIEW if re.search(r"review", str(given.get("subagent_type")), re.I) else OTHER
        elif name in ("Bash", "PowerShell", "Monitor"):
            command = str(given.get("command") or "")
            kind, use.text = command_kind(command, self.rules, self.scripts, cwd)
            use.kind = kind or (self.awaited(command) if not use.back and (name == "Monitor" or SLEEPS.search(without_here(command)[:5000])) else OTHER)
        elif name in ("TaskStop", "KillShell", "KillBash"):  # 멈춘 일은 더 기다리지 않는다
            for task in [t for t in self.running if t in json.dumps(given)]:
                del self.running[task]
        elif name in ("TaskOutput", "BashOutput"):
            use.kind = self.awaited(json.dumps(given))

    def awaited(self, text):
        """기다리는 명령이 기다린 일의 종류. 뒤에서 도는 일의 번호가 적혀 있거나 도는 일이 하나뿐일 때만 안다."""
        named = [u for task, u in self.running.items() if task in text]
        kinds = {self.uses[u].kind for u in named or self.running.values()}
        return kinds.pop() if len(kinds) == 1 else WAIT

    def result(self, at, block):
        use = self.uses.get(block.get("tool_use_id"))
        if not use:
            return None
        said = block.get("content")
        said = said if isinstance(said, str) else " ".join(str(b.get("text") or "")[:2000] for b in said or [] if isinstance(b, dict))
        task = re.search(r"\A[^\n]{0,80}running in background with ID: ([\w-]+)|^agentId: ([\w-]+)", said[:2000], re.M)
        if task and (use.back or use.name in ("Agent", "Task", "Bash", "PowerShell")):
            use.back = True
            self.running[task.group(1) or task.group(2)] = block.get("tool_use_id")
        else:
            use.end = at
        return use

    def told(self, at, text):
        """뒤에서 돌던 일이 끝났다는 알림: 그 일의 Use 또는 None."""
        task, tool = re.search(r"<task-id>([^<]+)|<agent-message from=\"([\w-]+)", text), re.search(r"<tool-use-id>([^<]+)", text)
        key = (self.running.pop(task.group(1) or task.group(2), None) if task else None) or (tool.group(1) if tool else None)
        use = self.uses.get(key)
        if use and use.end is None:
            use.end = at
        return use

    def add(self, at, kind, limit):
        a = self.prev
        if at - a > limit * 1.5 + 300:
            self.slept.append((a + limit, at))
            at = a + limit
        self.spans.append((a, at, kind))

    def row(self, d, at):
        if d["type"] == "attachment":  # 일하는 도중에 온 알림. 기다린 시간은 아니다
            self.told(at, str(d["attachment"].get("prompt") or ""))
            return
        content = (d.get("message") or {}).get("content")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        kind, limit, waited = THINK, LIMITS[THINK], False
        results = [b for b in blocks if b.get("type") == "tool_result"]
        if d["type"] == "assistant":
            for b in blocks:
                if b.get("type") == "tool_use":
                    self.start_use(at, b, d.get("cwd"))
        elif results:
            waited = any(b.get("tool_use_id") in self.asked for b in results)
            uses = [u for u in (self.result(at, b) for b in results) if u]
            kind = uses[0].kind if uses else OTHER
            if uses and uses[0].back:  # 뒤에서 돌리기 시작한 것은 그 일의 시간이 아니다
                kind = OTHER
            limit = uses[0].limit() if uses else LIMITS["도구"]
        else:  # 뒤에서 돌던 일이 끝났다는 알림이나 스킬 본문은 사람의 말이 아니다
            source = (d.get("origin") or {}).get("kind")
            waited = not d.get("isMeta") and d.get("promptSource") != "system" and source in (None, "human")
            if not waited and (not d.get("isMeta") or source in ("peer", "task-notification")):
                use = self.told(at, content if isinstance(content, str) else " ".join(str(b.get("text") or "") for b in blocks))
                kind, limit = use.kind if use else WAIT, LIMITS[WAIT]
        if self.prev is not None and at > self.prev and not waited:
            self.add(at, kind, limit)
        self.prev = max(at, self.prev or at)


STAMP = re.compile(rb'"timestamp": ?"([^"]+)"')
MARGIN = 3600  # 시작 전에 뒤에서 돌리기 시작한 일을 알아보려고 더 읽는 시간


def read_talk(path, root, rules, start, end, ids):
    """start~end의 대화 하나. 그 밖의 줄은 스크립트를 만든 것만 읽는다. 기록이 수백 MB여도 빠르도록 필요한 줄만 푼다."""
    talk, left = Talk(root, rules), {i: i.encode("utf-8") for i in ids}
    low, high = (datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S").encode() for t in (start - MARGIN, end + 1))
    with open(path, "rb") as f:
        for line in f:
            for i in [i for i, b in left.items() if b in line]:
                talk.ids.add(i)
                del left[i]
            if b'"timestamp"' not in line or not any(x in line for x in (b'"user"', b'"assistant"', b'"queued_command"')):
                continue
            at = STAMP.findall(line)
            early = at and all(x.endswith(b"Z") and x < low for x in at)
            if at and all(x.endswith(b"Z") and x > high for x in at):
                continue
            if early and not (b'"tool_use"' in line and re.search(rb"\.(?:sh|ps1|py|bat|cmd)\b", line) and re.search(rb'"name": ?"(?:Write|Edit)"|<<', line)):
                continue
            try:
                d = json.loads(line.decode("utf-8", "replace"))
            except (ValueError, RecursionError):
                continue
            if not isinstance(d, dict) or d.get("isSidechain") or d.get("type") not in ("user", "assistant") and not (
                    d.get("type") == "attachment" and isinstance(d.get("attachment"), dict) and d["attachment"].get("type") == "queued_command"):
                continue
            t = _stamp(d.get("timestamp"))
            if t is None:
                continue
            try:  # 기록의 모양은 Claude Code가 정하고 바뀔 수 있다. 낯선 줄 하나 때문에 카드의 상태를 못 바꾸면 안 된다
                if t < start - MARGIN:
                    for b in d["message"]["content"]:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            talk.scripts.learn(b.get("name"), b["input"])
                elif t <= end + 1:
                    talk.row(d, t)
            except Exception:
                talk.odd += 1
    return talk


def read_talks(root, lay, start, end, ids=()):
    """(대화들, 다 읽지 못한 기록 수, 알릴 것 [한 줄]). start와 end는 초."""
    try:
        rules = command_rules(read_text(root, lay.paths["techStack"]), npm_scripts(root))
    except (OSError, NotUtf8):
        rules = []
    out, bad = [], 0
    for p in _transcripts(root):
        try:
            if os.path.getmtime(p) >= start:
                out.append(read_talk(p, root, rules, start, end, ids))
                bad += out[-1].odd > 0
        except OSError:
            bad += 1
    return out, bad, [] if rules else [f"{lay.paths['techStack']}의 명령 표에서 시험과 빌드 명령을 찾지 못해 모두 {OTHER}으로 셈"]


class Tally:
    """구간들에서 일한 시간: 종류별 초, 잠든 초, 시험의 횟수, 시험 명령 {글: (횟수, 초)}, 전체 시험 한 번에 가장 오래 걸린 초."""

    def __init__(self, talks, windows):
        self.seconds, self.runs, self.commands, self.longest = Counter(), Counter(), {}, 0
        work, slept, uses = [], [], {}
        for t in talks:
            for a, b in windows:
                work += [(max(x, a), min(y, b), k) for x, y, k in t.spans if y > a and x < b]
                slept += [(max(x, a), min(y, b)) for x, y in t.slept if y > a and x < b]
            uses.update({i: u for i, u in t.uses.items() if any(a <= u.at < b for a, b in windows)})
        last = None
        for a, b, kind in sorted(work):  # 겹친 구간은 한 번만 센다
            if last is None or b > last:
                self.seconds[kind] += b - (a if last is None else max(a, last))
                last = b
        self.work = sum(self.seconds.values())
        self.slept = union(slept + [(a, b) for a, b, _ in work]) - union([(a, b) for a, b, _ in work])
        self.found = bool(work)
        for u in uses.values():
            if u.kind in (FULL, PART) and u.text:
                self.runs[u.kind] += 1
                took = min(u.end - u.at, u.limit()) if u.end else 0
                n, s = self.commands.get(u.text, (0, 0))
                self.commands[u.text] = n + 1, s + took
                if u.kind == FULL:
                    self.longest = max(self.longest, took)


def union(spans):
    total, last = 0, None
    for a, b in sorted(spans):
        if last is None or b > last:
            total += b - (a if last is None else max(a, last))
            last = b
    return total


# 카드의 줄

def _minutes(text):
    m = re.match(r"\s*(?:(\d+)시간)?\s*(?:(\d+)분)?", text)
    return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)


def _show(n):
    return f"{n // 60}시간" + (f" {n % 60}분" if n % 60 else "") if n >= 60 else f"{n}분"


def share(seconds, minutes):
    """종류별 초를 합이 꼭 minutes가 되는 분으로 바꾼다 (버린 나머지가 큰 것부터 1분씩)."""
    total = sum(seconds.values())
    if not total:
        return Counter({UNKNOWN: minutes})
    exact = {k: s * minutes / total for k, s in seconds.items()}
    out = Counter({k: int(x) for k, x in exact.items()})
    for k in sorted(exact, key=lambda k: int(exact[k]) - exact[k])[:minutes - sum(out.values())]:
        out[k] += 1
    return out


def read_split(value):
    """`시간 나눔` 줄: ({종류: 분}, {종류: 횟수})."""
    spent, runs = Counter(), Counter()
    for k, t, n in re.findall(r"(" + "|".join(KINDS) + r") ((?:\d+시간)? ?(?:\d+분)?)(?:\((\d+)번\))?", value or ""):
        spent[k] += _minutes(t)
        runs[k] += int(n or 0)
    return spent, runs


def show_split(spent, runs):
    return ", ".join(f"{k} {_show(spent[k])}" + (f"({runs[k]}번)" if runs[k] else "") for k in KINDS if spent[k] or runs[k])


def left_out(wait, slept):
    """걸린 시간 뒤에 적을 뺀 시간."""
    parts = [f"{k} {_show(n)}" for k, n in (("답 기다림", wait), ("잠든 시간", slept)) if n]
    return f" ({', '.join(parts)} 제외)" if parts else ""


def time_of(text):
    try:
        return datetime.strptime(text.strip(), FORMAT)
    except ValueError:
        return None


def stamp_card(text, old, new, root, lay, tid, now=None):
    """카드 본문에 시각을 적어 돌려준다: (본문, 바뀐 것 [한 줄], 알릴 것 [한 줄])."""
    if (old == "진행") == (new == "진행"):
        return text, [], []
    now = now or datetime.now()
    v, notes = {k: card_field(text, k) or "" for k in STAMPS}, []
    if new == "진행":
        rest = v["멈춘 때"] or v["끝"]
        if v["시작"] and time_of(rest):
            v["쉰 때"] = ", ".join(x for x in (v["쉰 때"], f"{rest} ~ {now.strftime(FORMAT)}") if x)
        v["다시 시작" if v["시작"] else "시작"] = now.strftime(FORMAT)
        v["끝"] = v["멈춘 때"] = ""
        said = ["시작 " + now.strftime("%H:%M")]
    else:
        start = time_of(v["다시 시작"] or v["시작"])
        if not start:
            return text, [], []  # 시작을 적지 않은 카드 (이 기능이 생기기 전에 시작함)
        a, b = start.timestamp(), max(now.timestamp(), start.timestamp())
        talks, bad, told = read_talks(root, lay, a, b, [tid])
        t = Tally([x for x in talks if tid in x.ids], [(a, b)])
        before, prev = _minutes(v["걸린 시간"]), v["걸린 시간"]
        here = max(round((t.work if t.found else b - a) / 60), 0 if before else 1)
        gone = {k: (lambda m: _minutes(m.group(1)) if m else 0)(re.search(k + r" ((?:\d+시간)? ?(?:\d+분)?)", prev)) for k in ("답 기다림", "잠든 시간")}
        if t.found:
            gone["답 기다림"] += round((b - a - t.work - t.slept) / 60)
            gone["잠든 시간"] += round(t.slept / 60)
        v["걸린 시간"] = _show(before + here) + (" (답 기다림 포함)" if not t.found or "포함" in prev else left_out(gone["답 기다림"], gone["잠든 시간"]))
        spent, runs = read_split(v["시간 나눔"])
        if t.found or spent:
            spent[UNKNOWN] += max(before - sum(spent.values()), 0)  # 나누어 적기 전에 잰 시간
            spent += share(t.seconds, here)
            v["시간 나눔"] = show_split(spent, runs + t.runs)
        v["다시 시작"] = v["멈춘 때"] = ""
        v["끝" if new in DONE_STATES else "멈춘 때"] = now.strftime(FORMAT)
        said = ["걸린 시간 " + v["걸린 시간"]] + (["시간 나눔 " + v["시간 나눔"]] if v["시간 나눔"] else [])
        if not t.found:
            notes.append("대화 기록을 찾지 못해 시간을 나누지 못함" if not bad else f"대화 기록 {bad}개를 읽지 못해 시간을 나누지 못함")
        elif bad:
            notes.append(f"대화 기록 {bad}개를 읽지 못해 빠진 시간이 있을 수 있음")
        if t.found:
            notes += told
        if t.slept >= 60 and "포함" in prev:  # 걸린 시간 뒤에는 적을 자리가 없다
            notes.append(f"이번에 뺀 잠든 시간: {_show(round(t.slept / 60))}")
        if t.longest:
            notes.append(f"전체 시험 한 번에 가장 오래 걸린 시간: {_show(max(round(t.longest / 60), 1))}")
        most = max((n for n, _ in t.commands.values()), default=0)
        if most > 1:
            notes.append(f"같은 시험 명령을 가장 많이 되풀이한 횟수: {most}번")
    text = re.sub(r"^- (?:" + "|".join(STAMPS) + r"):.*\n?", "", text, flags=re.M)
    add = "".join(f"\n- {k}: {v[k]}" for k in STAMPS if v[k])
    return re.sub(r"^- 상태:.*$", lambda m: m.group(0) + add, text, count=1, flags=re.M), said, notes


# 모아 보기

def card_windows(text, now):
    """카드가 진행이었던 구간 [(시작 초, 끝 초)]. 시작을 적지 않았으면 빈 목록."""
    start, end = time_of(card_field(text, "시작") or ""), time_of(card_field(text, "끝") or card_field(text, "멈춘 때") or "")
    if not start:
        return []
    if card_field(text, "걸린 시간") and not end:  # 멈춘 때를 적지 않던 때에 막힌 카드: 아는 것은 다시 시작한 뒤뿐이다
        again = time_of(card_field(text, "다시 시작") or "")
        if not again:
            return []
        if not card_field(text, "쉰 때"):
            return [(again.timestamp(), now.timestamp())]
    at, out = start.timestamp(), []
    for a, b in re.findall(r"(\d{4}-\d\d-\d\d \d\d:\d\d) ~ (\d{4}-\d\d-\d\d \d\d:\d\d)", card_field(text, "쉰 때") or ""):
        out.append((at, time_of(a).timestamp() + 60))  # 시각은 분까지만 적는다
        at = time_of(b).timestamp()
    out.append((at, end.timestamp() + 60 if end else now.timestamp()))
    return [(a, b) for a, b in out if b > a]


def without(windows, others):
    """구간에서 다른 구간들을 뺀 것."""
    for x, y in others:
        windows = [p for a, b in windows for p in ((a, min(b, x)), (max(a, y), b)) if p[1] > p[0]]
    return windows


def phase_report(root, lay, name):
    now = datetime.now()
    files = doc_files(root, lay)
    arc = lay.dir_of("archive")
    phases = [f for f in files if lay.is_phase(f) and not f.startswith(arc)]
    archived = [f for f in files if lay.is_archived_phase(f)]
    if name:
        hit, done = lay.find_phase(phases, archived, name)
        chosen = hit or done
        if not chosen:
            print(f"Docket time: 단계 파일을 찾지 못했습니다: {name}", file=sys.stderr)
            return 1
    else:
        chosen = phases
    cards = {}  # 모든 카드의 구간. 쉰 때를 적지 않던 때의 카드에서 그사이에 한 다른 카드를 빼는 데 쓴다
    for f in files:
        folder = os.path.dirname(f) + ".md"
        tid = os.path.basename(f)[:-3]
        if f.endswith(".md") and folder in (*phases, *archived) and lay.task_re.fullmatch(tid):
            text = read_text(root, f)
            cards[f] = tid, text, card_windows(text, now)
    mine = {f: c for f, c in cards.items() if os.path.dirname(f) + ".md" in chosen}
    timed = [w for _, _, ws in mine.values() for w in ws]
    if not timed and not any(card_field(x, "걸린 시간") for _, x, _ in mine.values()):
        print("Docket time: 시각이 적힌 카드가 없습니다.")
        return 0
    timed = timed or [(now.timestamp(), now.timestamp())]
    talks, bad, told = read_talks(root, lay, min(a for a, _ in timed), max(b for _, b in timed), [t for t, _, _ in mine.values()])
    spent, runs, per, again, unknown, commands = Counter(), Counter(), Counter(), [], [], {}
    for f, (tid, text, windows) in mine.items():
        written = _minutes(card_field(text, "걸린 시간") or "")
        if not windows and not written:
            continue
        size = sum(b - a for a, b in windows)
        inner = [w for g, (_, _, ws) in cards.items() if g != f for w in ws if sum(b - a for a, b in ws) < size]
        t = Tally([x for x in talks if tid in x.ids], without(windows, inner))
        for c, (n, s) in t.commands.items():
            commands[c] = commands.get(c, (0, 0))[0] + n, commands.get(c, (0, 0))[1] + s
        s, r = read_split(card_field(text, "시간 나눔"))
        if not s and t.found:
            s, r = share(t.seconds, max(round(t.work / 60), 1)), t.runs
            s[UNKNOWN] += max(written - sum(s.values()), 0)  # 대화 기록이 일부만 남은 카드
            again.append(tid)
        if not s:
            unknown.append(tid)
            s = Counter({UNKNOWN: written})
        spent, runs = spent + s, runs + r
        per[tid] += sum(s.values())
    total = sum(spent.values())
    names = ", ".join(os.path.basename(p)[:-3] for p in chosen)
    print(f"Docket time: {names} — 카드 {len(per)}개, 걸린 시간 {_show(total)}")
    for k, n in sorted(((k, n) for k, n in spent.items() if n or runs[k]), key=lambda x: -x[1]):
        print(f"- {k} {_show(n)}" + (f"({runs[k]}번)" if runs[k] else "") + f", {n * 100 // max(total, 1)}%")
    if per:
        print("- 오래 걸린 카드: " + ", ".join(f"{t} {_show(n)}" for t, n in per.most_common(5)))
    for c, (n, s) in sorted(commands.items(), key=lambda x: -x[1][1])[:5]:
        print(f"- 시험 명령: {_show(round(s / 60))}, {n}번 — {c[:120]}")
    for why, ids in (("적힌 줄이 없어 대화 기록으로 다시 잰 카드", again), ("대화 기록이 없어 나눌 수 없는 카드", unknown)):
        if ids:
            print(f"- 참고: {why}: {', '.join(ids)}")
    for x in told:
        print("- 참고: " + x)
    if bad:
        print(f"- 참고: 다 읽지 못한 대화 기록 {bad}개")
    return 0


def job_marks(path, root, kind):
    """대화에 남은 이 특수 작업의 시작과 끝 [(초, 시작인지)]. 거절된 시작은 뺀다. 작업을 시작하며 그 앞의 문서 개정을 지운 것은 끝이다."""
    words = [x.encode("utf-8") for x in (kind, kind.replace(" ", ""), "진행", "시작하지 않았습니다")]
    rx = re.compile(r"docket\.sh[\"']?\s+(?:job\s+[\"']?" + kind.replace(" ", r"\s*") + r"[\"']?\s+(시작|끝)" + (r"|card\s+\S+\s+(진행)" if kind == "문서 개정" else "") + ")")
    out = {}
    with open(path, "rb") as f:
        for line in f:
            if b'"tool_' not in line or not any(w in line for w in words):
                continue
            try:
                d = json.loads(line.decode("utf-8", "replace"))
                if d.get("isSidechain"):
                    continue
                for b in d["message"]["content"]:
                    if b.get("type") == "tool_result" and re.search(r"Docket job: .*시작하지 않았습니다", str(b.get("content"))):
                        out.pop(b.get("tool_use_id"), None)
                    command = str(b["input"].get("command") or "") if b.get("type") == "tool_use" else ""
                    other = re.search(r"--root\s+[\"']?([^\"'\s]+)", command)
                    if other and os.path.normcase(os.path.abspath(other.group(1))) != os.path.normcase(os.path.abspath(root)):
                        continue
                    found = [(_stamp(d.get("timestamp")), x == "시작") for x, _ in (m.groups() if m.re.groups > 1 else (m.group(1), "") for m in rx.finditer(command))]
                    if found and found[0][0] is not None:
                        out[b.get("id")] = found
            except Exception:  # 낯선 모양의 줄 (read_talk와 같음)
                continue
    return [m for l in out.values() for m in l]


def job_report(root, lay, kind):
    status = lay.paths["status"]
    try:
        line = next((x for _, x in plain_lines(read_text(root, status)) if x.startswith(RUN)), RUN)
    except OSError:
        line = RUN
    if kind not in [j for j, _ in split_run(line[len(RUN):].strip())[1]]:
        print(f"Docket time: {kind}이(가) 진행 중이 아닙니다 (STATUS의 진행 중).", file=sys.stderr)
        return 1
    marks = []
    for p in _transcripts(root):
        try:
            marks += job_marks(p, root, kind)
        except OSError:
            continue
    # 지금 진행 중이므로 마지막 시작 뒤의 끝은 이 명령과 함께 부른 것이다. 중단했다 이으면 시작이 여럿이라 그 가운데 첫 것을 쓴다
    last = max((t for t, begin in marks if begin), default=0)
    ended = max((t for t, begin in marks if not begin and t < last), default=0)
    start = min((t for t, begin in marks if begin and t > ended), default=None)
    if start is None:
        print(f"Docket time: 대화 기록에서 {kind}을(를) 시작한 때를 찾지 못해 걸린 시간을 알 수 없습니다.", file=sys.stderr)
        return 1
    now = datetime.now().timestamp()
    key = kind.replace(" ", "")
    talks, _, told = read_talks(root, lay, start, now, [key, kind])
    t = Tally([x for x in talks if x.ids], [(start, now)])
    here = max(round(t.work / 60), 1)
    print(f"- 걸린 시간: {_show(here)}{left_out(round((now - start - t.work - t.slept) / 60), round(t.slept / 60))}")
    print(f"- 시간 나눔: {show_split(share(t.seconds, here), t.runs)}")
    for x in told:
        print("Docket time: " + x, file=sys.stderr)
    return 0


def main(argv):
    args = list(argv[1:])
    root = take_root(args)
    if root is None or len(args) > 1 or args and (not args[0].strip() or args[0].startswith("-")):
        print(USAGE, file=sys.stderr)
        return 2
    root, lay, code = open_repo(root, "Docket time")
    if code:
        return code
    kind = next((k for k in JOBS if args and k.replace(" ", "") == args[0].replace(" ", "")), None)
    try:
        return job_report(root, lay, kind) if kind else phase_report(root, lay, args[0] if args else "")
    except NotUtf8 as e:
        return stop_not_utf8(e, "Docket time")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
