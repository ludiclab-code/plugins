# LD — 문서 주도 개발

"새 프로젝트를 시작할 거야"라고 하면 인터뷰로 개요를 잡고, 기획·기술 스택·설계·개발 계획 문서를 차례로 만든 뒤, 작업 하나씩 개발하는 흐름을 이끄는 Claude Code 플러그인이다. 개발하면서 문서는 리비전을 올려 가며 고치고, 결정과 경과는 모두 저장소의 `docs/`에 남는다.

> **상태: 개발 중 (0.1.0).** 아직 스킬이 없다. 만드는 순서와 설계는 저장소의 [`docs/ld/plan.md`](../../docs/ld/plan.md)에 있다.

## 설치

```
claude plugin marketplace add ludiclab-code/plugins
claude plugin install ld@ludiclab
```

user 범위로 한 번 설치하면 된다. 이 체계를 쓰지 않는 폴더에서는 아무것도 하지 않는다.

## 훅

`docs/.ld.json`이 있는 저장소에서만 동작한다. `sh`(Windows는 Git Bash)와 Python 3(표준 라이브러리만)이 필요하며, 없으면 건너뛴다.

| 훅 | 시점 | 동작 |
| --- | --- | --- |
| 현황 불러오기 | 세션 시작 | `docs/STATUS.md`를 컨텍스트에 넣는다 |
| 비밀 정보 보호 | 파일 편집 전 | `.env`, 키·인증서 파일(`.pem`, `.key`, `.p12` 등), `.ssh/` 편집을 막는다 |
| 문서 누락 알림 | `git commit` 전 | 작업 커밋(`T-012`, 또는 `.ld.json`의 `taskPattern`)에 코드만 있고 문서나 일지가 없으면 경고만 한다 (옵션 `docMissingWarning`) |

문서 사전 점검: `sh scripts/ld.sh precheck [저장소]` — 머리말, 자리표시, 깨진 링크, 줄 수, 중복·정의 없는 ID, 작업 카드 필드. 문서 리뷰 전에 스킬이 돌린다.

## 쓰는 법 (완성 후)

- 새 프로젝트: `/ld:kickoff` 또는 "새 프로젝트를 시작할 거야"
- 이미 진행 중인 저장소: `/ld:adopt` — 문서 위치와 작업 ID는 그대로 두고 `docs/.ld.json`으로 연결한다 (`paths`, `phases`, `records`, `taskPattern`)
- 개발: `/ld:next`로 작업 하나를 커밋까지 진행

문서와 출력은 한국어다.
