"""Docket 시안 이미지: HTML 시안을 PNG로 찍고, 두 이미지를 나란히 놓은 비교 이미지를 만든다.

사용법: sh <plugin>/scripts/docket.sh shot <시안.html> [출력.png] [--size 360x360]
        sh <plugin>/scripts/docket.sh shot <http(s)://주소> <출력.png> [--size WxH]   (구현 화면 찍기)
        sh <plugin>/scripts/docket.sh shot compare <이전.png> <이후.png> <출력.png> [--labels 이전,이후]

- 크기: --size가 없으면 시안 HTML의 <meta name="docket-size" content="360x360">, 그것도 없으면 1280x800.
- 화면은 그 크기의 틀(iframe) 안에 넣어 찍는다. 창에서 바로 찍으면 창 테두리만큼 작게 배치되고,
  너비가 약 500보다 작으면 넓게 그린 화면의 오른쪽이 잘린다.
- 출력이 없으면 시안 파일 옆에 같은 이름의 .png.
- 브라우저: 환경 변수 DOCKET_BROWSER, 그다음 Edge·Chrome·Chromium을 찾아 헤드리스로 찍는다.
종료 코드 0 = 만듦, 1 = 만들지 못함 (브라우저 없음, 결과 없음), 2 = 사용법 오류.
표준 라이브러리만 쓴다. /docket:ui가 쓴다.
"""
import html
import http.client
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

USAGE = ("사용법: docket.sh shot <시안.html> [출력.png] [--size WxH]\n"
         "        docket.sh shot <http(s)://주소> <출력.png> [--size WxH]\n"
         "        docket.sh shot compare <이전.png> <이후.png> <출력.png> [--labels 이전,이후]")

CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]
NAMES = ["msedge", "microsoft-edge", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"]


def find_browser():
    env = os.environ.get("DOCKET_BROWSER")
    if env:
        return env if (os.path.isfile(env) or shutil.which(env)) else None
    for c in CANDIDATES:
        if os.path.isfile(c):
            return c
    for n in NAMES:
        p = shutil.which(n)
        if p:
            return p
    return None


def parse_size(s):
    m = re.fullmatch(r"\s*(\d+)\s*[xX×]\s*(\d+)\s*", s or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def size_from_html(path):
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r'<meta\s+name=["\'](?:docket|ld)-size["\']\s+content=["\']([^"\']+)["\']', text, flags=re.I)
    return parse_size(m.group(1)) if m else None


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def png_done(path):
    """PNG가 끝(IEND)까지 써졌는지."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return False
    return data[:8] == b"\x89PNG\r\n\x1a\n" and data[-8:-4] == b"IEND"


def wait_png(path, seconds=20):
    """새 Edge는 실행 명령이 먼저 끝나고 이미지를 나중에 쓰므로 다 써질 때까지 기다린다."""
    end = time.monotonic() + seconds
    while not png_done(path):
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def remove_profile(prof):
    """브라우저가 아직 임시 프로필을 쓰고 있을 수 있어 몇 번 다시 지운다."""
    for _ in range(20):
        shutil.rmtree(prof, ignore_errors=True)
        if not os.path.exists(prof):
            return
        time.sleep(0.25)


def refuses_frame(url):
    """다른 페이지의 틀 안에 들어가기를 거부하는 주소인지 (X-Frame-Options, frame-ancestors)."""
    if not re.match(r"^https?://", url):
        return False
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            head = r.headers
    except urllib.error.HTTPError as e:
        head = e.headers
    except (OSError, ValueError, http.client.HTTPException):
        return False  # 열 수 없는 주소의 오류는 브라우저가 그림으로 보여 준다
    policy = " ".join(head.get_all("Content-Security-Policy") or [])
    return bool(head.get("X-Frame-Options")) or "frame-ancestors" in policy.lower()


def capture(browser, src, out, size):
    """src(파일 또는 주소)를 size 크기의 화면으로 찍는다."""
    if refuses_frame(src):
        print("Docket shot: 주의: 이 주소는 틀 안에 넣는 것을 거부해(X-Frame-Options, frame-ancestors) 창에서 바로 찍습니다. "
              "화면이 조금 작게 배치되고, 너비가 500보다 작으면 오른쪽이 잘립니다. 개발 서버에서 이 헤더를 잠시 끄고 "
              "다시 찍거나, 직접 찍은 스크린샷을 쓰세요.", file=sys.stderr)
        return shoot(browser, src, out, size)
    url = src if is_url(src) else Path(os.path.abspath(src)).as_uri()
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0">'
            f'<iframe style="display:block;border:0;width:{size[0]}px;height:{size[1]}px"></iframe>'
            # 틀의 자리를 먼저 잡고 주소를 넣는다. 함께 넣으면 화면의 스크립트가 처음에 너비를 0으로 읽는다
            '<script>const f = document.querySelector("iframe"); f.getBoundingClientRect(); '
            f'f.src = {json.dumps(url).replace("<", chr(92) + "u003c")}</script></body></html>')
    with tempfile.TemporaryDirectory() as tmp:
        page_path = os.path.join(tmp, "frame.html")
        Path(page_path).write_text(page, encoding="utf-8")
        return shoot(browser, page_path, out, size)


def shoot(browser, html_path, out, size):
    out = os.path.abspath(out)
    if os.path.exists(out):
        os.remove(out)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    w, h = size
    prof = tempfile.mkdtemp(prefix="docket-shot-")
    try:
        args = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                "--no-default-browser-check", f"--user-data-dir={prof}", "--force-device-scale-factor=1",
                f"--window-size={w},{h}", f"--screenshot={out}",
                html_path if is_url(html_path) else Path(os.path.abspath(html_path)).as_uri()]
        try:
            subprocess.run(args, capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"Docket shot: 브라우저를 실행하지 못했습니다: {e}", file=sys.stderr)
            return False
        ok = wait_png(out)
    finally:
        remove_profile(prof)
    if not ok:
        print(f"Docket shot: 이미지가 만들어지지 않았습니다 ({browser}).", file=sys.stderr)
        return False
    return True


def is_url(s):
    return re.match(r"^(https?|file)://", s) is not None


def take_opt(args, name):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            v = args[i + 1]
            del args[i:i + 2]
            return v
        del args[i]
        return ""
    return None


def main(argv):
    args = list(argv[1:])
    size_opt = take_opt(args, "--size")
    labels_opt = take_opt(args, "--labels")
    if not args:
        print(USAGE, file=sys.stderr)
        return 2
    browser = find_browser()
    if not browser:
        print("Docket shot: Edge·Chrome·Chromium을 찾지 못했습니다. DOCKET_BROWSER에 브라우저 경로를 넣거나, HTML 시안만 두세요.",
              file=sys.stderr)
        return 1

    if args[0] == "compare":
        if len(args) != 4:
            print(USAGE, file=sys.stderr)
            return 2
        before, after, out = args[1:4]
        sizes = []
        for p in (before, after):
            s = png_size(p) if os.path.isfile(p) else None
            if not s:
                print(f"Docket shot: PNG 이미지가 아닙니다: {p}", file=sys.stderr)
                return 2
            sizes.append(s)
        labels = (labels_opt or "이전,이후").split(",", 1)
        if len(labels) < 2:
            labels.append("이후")
        gap, pad, label_h = 24, 16, 40
        w = pad * 2 + sizes[0][0] + gap + sizes[1][0]
        h = pad * 2 + label_h + max(sizes[0][1], sizes[1][1])
        cells = "".join(
            f'<figure><figcaption>{html.escape(lab.strip())}</figcaption>'
            f'<img src="{Path(os.path.abspath(p)).as_uri()}" width="{s[0]}" height="{s[1]}"></figure>'
            for lab, p, s in zip(labels, (before, after), sizes))
        page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>'
                f'body{{margin:0;padding:{pad}px;background:#fff;font:600 18px sans-serif;color:#222}}'
                f'main{{display:flex;gap:{gap}px;align-items:flex-start}}figure{{margin:0}}'
                f'figcaption{{height:{label_h}px;line-height:{label_h - 8}px}}img{{display:block;outline:1px solid #ccc}}'
                f'</style></head><body><main>{cells}</main></body></html>')
        with tempfile.TemporaryDirectory() as tmp:
            page_path = os.path.join(tmp, "compare.html")
            Path(page_path).write_text(page, encoding="utf-8")
            if not shoot(browser, page_path, out, (w, h)):
                return 1
        print(f"Docket shot: 비교 이미지 {out} ({w}x{h}, {labels[0].strip()} | {labels[1].strip()})")
        return 0

    src = args[0]
    if is_url(src):
        if len(args) < 2:
            print("Docket shot: 주소를 찍을 때는 출력 파일을 적어야 합니다.", file=sys.stderr)
            return 2
        out = args[1]
        default = (1280, 800)
    else:
        if not os.path.isfile(src):
            print(f"Docket shot: 시안 파일이 없습니다: {src}", file=sys.stderr)
            return 2
        out = args[1] if len(args) > 1 else os.path.splitext(src)[0] + ".png"
        default = size_from_html(src) or (1280, 800)
    size = parse_size(size_opt) if size_opt is not None else default
    if not size:
        print(f"Docket shot: 크기 '{size_opt}'는 WxH 형식이 아닙니다.", file=sys.stderr)
        return 2
    if not capture(browser, src, out, size):
        return 1
    print(f"Docket shot: {out} ({size[0]}x{size[1]})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
