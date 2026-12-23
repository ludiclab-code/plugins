"""작업 카드 형식 검사: 단계 파일 plan/phase-N.md의 목록에 있는 카드 파일(plan/phase-N/<ID>.md)마다
필드가 모두 있는지, 링크한 문서가 있는지, 목록 상태와 카드 상태가 같은지 본다 (conventions §6).

사용법: python tools/docket-test/check_cards.py <phase-N.md>
종료 코드 0이면 통과.
"""
import os, re, sys

FIELDS = ["상태", "종류", "목표", "근거", "선행 작업", "완료 기준", "검증 방법", "바뀔 파일", "읽을 것", "바뀔 것 같은 문서", "크기"]
STATES = {"대기", "진행", "완료"}  # 막힘은 "막힘(이유)" 형태
LIST = re.compile(r"^- \[([^\]]+)\]\(([^)\s]+)\)(.*)$", re.M)


def check(card_path, list_state):
    text = open(card_path, encoding="utf-8").read()
    base = os.path.dirname(card_path)
    head = text.splitlines()[0] if text else ""
    fields = dict(re.findall(r"^- ([^:\n]+): (.*)$", text, flags=re.M))
    probs = [f"'{f}' 없음" for f in FIELDS if not fields.get(f, "").strip()]
    st = fields.get("상태", "")
    if st and st not in STATES and not st.startswith("막힘"):
        probs.append(f"상태 값 '{st}'")
    if re.split(r"[\s(]", st, 1)[0] != list_state:
        probs.append(f"목록 상태 '{list_state}'와 카드 상태 '{st}'가 다름")
    if fields.get("종류") not in ("기능", "정리"):
        probs.append(f"종류 값 '{fields.get('종류')}'")
    if fields.get("크기") not in ("S", "M", "L"):
        probs.append(f"크기 값 '{fields.get('크기')}'")
    for f in ("근거", "읽을 것"):
        for link in re.findall(r"\]\(([^)#]+)", fields.get(f, "")):
            if not os.path.exists(os.path.normpath(os.path.join(base, link))):
                probs.append(f"{f}의 링크 없음: {link}")
    if "{{" in text:
        probs.append("자리표시 남음")
    return head, probs


def main(path):
    text = open(path, encoding="utf-8").read()
    base = os.path.dirname(path)
    items = LIST.findall(text)
    bad = 0
    if re.search(r"^### ", text, flags=re.M):
        print("BAD 단계 파일 안에 카드 본문(### …)이 있음: 카드 파일로 옮길 것")
        bad += 1
    for tid, link, rest in items:
        m = re.search(r"—\s*([^\s,(]+)", rest)
        card = os.path.normpath(os.path.join(base, link))
        if not os.path.isfile(card):
            print(f"BAD {tid}  카드 파일 없음: {link}")
            bad += 1
            continue
        head, probs = check(card, m.group(1) if m else "")
        print(("OK  " if not probs else "BAD ") + head.lstrip("# ") + ("" if not probs else "  " + "; ".join(probs)))
        bad += bool(probs)
    print(f"카드 {len(items)}개, 문제 {bad}개")
    return 1 if bad or not items else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
