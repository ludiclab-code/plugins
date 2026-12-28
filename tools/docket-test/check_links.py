"""문서 링크 검사: 저장소의 docs/와 CLAUDE.md, README.md, plugins/*/README.md, apps/*/README.md 안 상대 Markdown 링크가 실제 파일을 가리키는지 본다.

사용법: python tools/docket-test/check_links.py <저장소 폴더>
종료 코드 0이면 깨진 링크 없음.
"""
import glob, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "plugins", "docket", "scripts"))
from docket_format import LINK, link_path, strip_code  # noqa: E402  precheck와 같은 기준으로 코드를 거르고 링크를 푼다

def files(root):
    for name in ("CLAUDE.md", "README.md"):
        p = os.path.join(root, name)
        if os.path.isfile(p):
            yield p
    for top in ("plugins", "apps"):
        yield from sorted(glob.glob(os.path.join(glob.escape(root), top, "*", "README.md")))
    for dp, dns, fns in os.walk(os.path.join(root, "docs")):
        for f in fns:
            if f.endswith(".md"):
                yield os.path.join(dp, f)

def main(root):
    checked = broken = 0
    for p in files(root):
        with open(p, encoding="utf-8") as f:
            text = strip_code(f.read())  # 코드 블록과 인라인 코드 안은 링크가 아님
        for target in LINK.findall(text):
            path = link_path(target)
            if path is None:
                continue
            checked += 1
            if not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(p), path))):
                broken += 1
                print(f"깨짐: {os.path.relpath(p, root)} → {target}")
    print(f"링크 {checked}개 검사, 깨진 링크 {broken}개")
    return 1 if broken else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
