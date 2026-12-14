"""작업 카드 형식 검사: plan/phase-N.md의 카드마다 필드가 모두 있는지, 링크한 문서가 있는지 본다.

사용법: python tools/ld-test/check_cards.py <phase-N.md>
종료 코드 0이면 통과.
"""
import os, re, sys

FIELDS = ["상태", "종류", "목표", "근거", "선행 작업", "완료 기준", "검증 방법", "바뀔 파일", "읽을 것", "바뀔 것 같은 문서", "크기"]
STATES = {"대기", "진행", "완료"}  # 막힘은 "막힘(이유)" 형태

def main(path):
    text = open(path, encoding="utf-8").read()
    base = os.path.dirname(path)
    cards = re.split(r"^### ", text, flags=re.M)[1:]
    bad = 0
    for c in cards:
        head = c.splitlines()[0]
        fields = dict(re.findall(r"^- ([^:\n]+): (.*)$", c, flags=re.M))
        probs = [f"'{f}' 없음" for f in FIELDS if not fields.get(f, "").strip()]
        st = fields.get("상태", "")
        if st and st not in STATES and not st.startswith("막힘"):
            probs.append(f"상태 값 '{st}'")
        if fields.get("종류") not in ("기능", "정리"):
            probs.append(f"종류 값 '{fields.get('종류')}'")
        if fields.get("크기") not in ("S", "M", "L"):
            probs.append(f"크기 값 '{fields.get('크기')}'")
        for f in ("근거", "읽을 것"):
            for link in re.findall(r"\]\(([^)#]+)", fields.get(f, "")):
                if not os.path.exists(os.path.normpath(os.path.join(base, link))):
                    probs.append(f"{f}의 링크 없음: {link}")
        if "{{" in c:
            probs.append("자리표시 남음")
        print(("OK  " if not probs else "BAD ") + head + ("" if not probs else "  " + "; ".join(probs)))
        bad += bool(probs)
    print(f"카드 {len(cards)}개, 문제 {bad}개")
    return 1 if bad or not cards else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
