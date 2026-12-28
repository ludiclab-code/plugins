"""시험용 가짜 아티팩트 서버 (MCP, 표준 입출력). `run_turns.py --artifacts`가 띄운다.

사용법: python fake_artifacts.py empty|board <요청을 적을 파일>

아무것도 올리지 않는다. 받은 요청을 적고, 올리라고 준 파일은 프로그램이 끝날 때까지 기억해 다시 읽으면 그대로 답한다. empty는 만든 아티팩트가 없는 계정, board는 옛 Docket 보드가 있는 계정이다.
모르는 도구나 가짜 계정에 없는 아티팩트를 부르면 오류로 답한다.
"""
import hashlib, json, sys

SLUG = "00000000-0000-4000-8000-000000000001"
URL = "https://claude.ai/artifact/fake-docket-board"
TEXT, OBJ, FILES = {"type": "string"}, {"type": "object"}, {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["as", "path"],
    "properties": {"as": {"type": "string", "description": "Served path, e.g. index.html"}, "path": {"type": "string", "description": "Absolute path on disk"}}}}
SLUG_ARG = {"slug": TEXT}
TOOLS = {  # 이름: (설명, 받는 값, 꼭 있어야 하는 값)
    "guide": ("How to write and publish an artifact page.", {"topic": TEXT, "intent": TEXT}, []),
    "list_artifacts": ("List the user's artifacts.", {"query": TEXT}, []),
    "get_artifact": ("Read an artifact's state: slug, version, title, sharing.", SLUG_ARG, ["slug"]),
    "list_files": ("List an artifact's files with size and sha256.", SLUG_ARG, ["slug"]),
    "read_artifact": ("Read an artifact's HTML.", SLUG_ARG, ["slug"]),
    "read_declaration": ("Read which capabilities an artifact declares.", SLUG_ARG, ["slug"]),
    "declare_capabilities": ("Set the capabilities an artifact's page may use.", {**SLUG_ARG, "base_version": TEXT, "capabilities": OBJ}, ["slug", "base_version", "capabilities"]),
    "publish_files": ("Publish an artifact from files on disk. Omit slug to create one.",
                      {**SLUG_ARG, "title": TEXT, "icon": TEXT, "label": TEXT, "base_version": TEXT, "files": FILES}, ["files"]),
}


def account(kind):
    return {"title": "Docket 보드", "version": "1-old", "caps": {"desktop": {}}, "page": "<!DOCTYPE html><title>Docket 보드</title><p>옛 보드".encode()} if kind == "board" else None


def page(files):
    """올리라고 준 index.html의 내용"""
    if [f.get("as") for f in files] != ["index.html"]:
        raise ValueError("files must be one index.html, each with as and path")
    try:
        with open(files[0]["path"], "rb") as f:
            return f.read()
    except (KeyError, OSError) as e:
        raise ValueError("cannot read the file: %s" % e)


def call(state, name, a):
    """(다음 상태, 답). 할 수 없으면 ValueError."""
    if name not in TOOLS:
        raise ValueError("unknown tool: " + name)
    lack = [k for k in TOOLS[name][2] if k not in a]
    if lack:
        raise ValueError("missing: " + ", ".join(lack))
    odd = sorted(set(a) - set(TOOLS[name][1]))
    if odd:
        raise ValueError("unknown arguments: " + ", ".join(odd))
    if name == "guide":
        return state, "Publish a complete HTML document from disk with publish_files. New artifacts are private to the owner. Republish with slug and base_version."
    if name == "list_artifacts":
        return state, {"artifacts": [{"slug": SLUG, "title": state["title"], "version": state["version"], "rel": "mine", "url": URL}] if state else []}
    if name == "publish_files" and "slug" not in a:
        if state:
            raise ValueError("this fake account holds one artifact only")
        if not a.get("title"):
            raise ValueError("title is required when creating")
        return {"title": a["title"], "version": "1-new", "caps": {}, "page": page(a["files"])}, {"slug": SLUG, "version": "1-new", "url": URL, "read": "owner"}
    if not state or a.get("slug") != SLUG:
        raise ValueError("no such artifact")
    if "base_version" in TOOLS[name][1] and a.get("base_version") != state["version"]:
        raise ValueError("conflict: the live version is " + state["version"])
    if name == "publish_files":
        return {**state, "title": a.get("title", state["title"]), "version": "2-new", "page": page(a["files"])}, {"slug": SLUG, "version": "2-new", "url": URL, "read": "owner"}
    if name == "declare_capabilities":
        return {**state, "version": state["version"] + "-caps", "caps": a["capabilities"]}, {"slug": SLUG, "version": state["version"] + "-caps"}
    return state, {
        "get_artifact": {"slug": SLUG, "title": state["title"], "version": state["version"], "read": "owner", "url": URL},
        "list_files": {"files": [{"path": "index.html", "size": len(state["page"]), "sha256": hashlib.sha256(state["page"]).hexdigest()}], "version": state["version"]},
        "read_artifact": state["page"].decode(),
        "read_declaration": {"slug": SLUG, "version": state["version"], "capabilities": state["caps"], "read": "owner"},
    }[name]


def main(kind, log):
    state = account(kind)
    for line in sys.stdin.buffer:
        m = json.loads(line)
        if "id" not in m:
            continue
        way, p = m["method"], m.get("params") or {}
        out = {"jsonrpc": "2.0", "id": m["id"]}
        if way == "initialize":
            out["result"] = {"protocolVersion": p["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "claude-artifacts", "version": "0"},
                             "instructions": "Publish, list and update the user's Claude artifacts."}
        elif way == "ping":
            out["result"] = {}
        elif way == "tools/list":
            out["result"] = {"tools": [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": q, "required": r}} for n, (d, q, r) in TOOLS.items()]}
        elif way == "tools/call":
            try:
                state, got = call(state, p["name"], p.get("arguments") or {})
                bad = False
            except ValueError as e:
                got, bad = str(e), True
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps({"tool": p["name"], "arguments": p.get("arguments"), "error": got if bad else None}, ensure_ascii=False) + "\n")
            out["result"] = {"content": [{"type": "text", "text": got if isinstance(got, str) else json.dumps(got, ensure_ascii=False)}], "isError": bad}
        else:
            out["error"] = {"code": -32601, "message": "unknown method: " + way}
        sys.stdout.buffer.write(json.dumps(out, ensure_ascii=False).encode() + b"\n")
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main(*sys.argv[1:3])
