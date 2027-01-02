# 단계 8 시안

`/docket:ui`로 만든다. 화면마다 HTML 원본과 PNG 이미지를 함께 두고, 이미지는 `docket.sh shot`으로 다시 만들 수 있다. 리비전과 이력을 두지 않는다. 시안의 상태(`필요`, `초안`, `확정`)는 여기가 아니라 작업 카드의 `시안` 줄에 적는다.

모두 아래로 스크롤한 모습이다.

| 화면 | 시안 | 관련 작업 | 날짜 |
| --- | --- | --- | --- |
| board-top-a: (가) 이름, 요약, 탭을 모두 고정 | [HTML](board-top-a.html) · [PNG](board-top-a.png) | T-085 | 2027-01-02 |
| board-top-b: (나) 요약을 한 줄로 접고 이름과 탭을 고정 | [HTML](board-top-b.html) · [PNG](board-top-b.png) | T-085 | 2027-01-02 |
| board-top-b-narrow: (나)의 좁은 창 | [HTML](board-top-b-narrow.html) · [PNG](board-top-b-narrow.png) | T-085 | 2027-01-02 |
| board-top-b: 시안과 구현 비교 | [PNG](board-top-b-compare-T-085.png) · [구현](board-top-b-built-T-085.png) | T-085 | 2027-01-02 |
| board-top-b-narrow: 시안과 구현 비교 | [PNG](board-top-b-narrow-compare-T-085.png) · [구현](board-top-b-narrow-built-T-085.png) | T-085 | 2027-01-02 |

## 새 디자인 값

UI 스펙이 없을 때 받아들인 값을 여기 적는다. UI 스펙을 만들면 그리로 옮긴다.

사용자가 (나)를 골랐다 (2027-01-02). (가)는 견주어 본 것으로 남긴다.

- 접힌 한 줄: 프로젝트 이름 18px, 버튼 높이 36px, 진행 막대 120x6px
