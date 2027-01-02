# 결정 기록 목록

채택된 결정만 한 줄씩 적는다. 대체된 ADR은 `archive/decisions/`로 옮긴다. 리비전과 이력을 두지 않는다.

Docket 도입 전의 결정은 [제작 계획](../archive/docket/plan.md) 2절과 11절, [STATUS.md](../docket/STATUS.md)의 최근 결정에 있다.

| ADR | 제목 | 날짜 | 한 줄 요약 |
| --- | --- | --- | --- |
| [ADR-0001](0001-format-reading-module.md) | 문서 형식을 읽는 코드를 `docket_format.py` 하나에 모으기 | 2026-12-24 | 형식 읽기와 상태값은 새 모듈, 위치와 작업 ID는 `docket_paths.py`. 읽기 차이는 T-026에서 맞춤 |
| [ADR-0002](0002-local-board-app.md) | 로컬 보드 앱을 이 저장소에 두고, 보드가 환경을 연결 층으로 쓰게 하기 | 2026-12-28 | 앱은 `apps/docket-board/`, 보드는 하나. 환경에 따라 다른 일은 연결 층 한 절에 모으고, 앱은 명령의 글 대신 전용 기능을 준다. 버전을 따로 올린다는 부분은 D-013이 바꿈: 항상 플러그인과 같은 버전 ([tech-stack.md](../tech-stack.md)) |
| [ADR-0003](0003-file-module.md) | 저장소의 파일을 읽고 쓰고 옮기는 코드를 `docket_files.py`에 모으기 | 2027-01-02 | 파일 다루기와 저장소를 여는 절차는 새 모듈, 위치와 작업 ID는 `docket_paths.py`, 링크 고치기는 `docket_format.py` |
