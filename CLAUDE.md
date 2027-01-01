# LudicLab Plugins

Claude Code 플러그인 모음. 지금은 Docket 플러그인(`plugins/docket/`) 하나가 있다.

이 저장소는 Docket 플러그인 방식으로 진행한다. 문서는 `docs/`에 한국어로 쓰고, 먼저 `docs/docket/STATUS.md`를 읽는다. 문서 위치는 `docs/.docket.json`에 있고, 규칙은 `plugins/docket/reference/conventions.md`를 따른다.

## 절대 원칙

- `docs/docket/overview.md`의 절대 원칙을 따른다.
- 공개 저장소다. 실제 프로젝트 이름과 내용, 개인 정보, 비밀 값을 파일이나 커밋 메시지에 적지 않는다. 다른 프로젝트는 "프로젝트 A"처럼 적는다.

## 명령

- 전체 테스트: `python tools/docket-test/test_hooks.py -j 8`
- 링크 검사: `python tools/docket-test/check_links.py .`
- 나머지는 `docs/tech-stack.md`에 있다.

## 검증 범위

- 고치는 동안에는 바뀐 부분의 테스트만 돌린다. 전체 테스트는 커밋 전에 마지막 코드로 한 번 돌린다.
- 이미 통과한 테스트를 다시 돌리거나, 요청 없이 성능 측정이나 전후 비교를 하지 않는다.
- 데이터 이전처럼 위험한 변경이나 재현이 어려운 버그는 필요한 만큼 확인한다.
- 요청한 일만 한다. 다른 할 일이 보이면 끝에 적기만 한다.

## 작업 방식

- 작업은 `/docket:next`로 한다. 작업 하나 = 커밋 하나 = 일지 하나. 진행 중인 작업은 하나만 둔다.
- 작업 ID는 `T-015` 다음 번호부터 쓴다. 일지의 `T-077`은 시험용 예시라 세지 않는다.
- 커밋 메시지는 `docket: T-NNN 요약`, 문서만 바꾸면 `docket: DOC: 요약`, 저장소 공통 변경은 `repo: 요약`.
- 커밋 작성자는 `ludiclab-code`로 한다.
- 커밋은 사용자 승인 후에만 한다. 단계 파일의 `진행 방식`이 `단계 이어서`면 그 단계의 작업 커밋은 승인된 것으로 본다. 푸시는 요청할 때만 한다.
- `카드마다`일 때는 다음 작업 전에 `/clear`로 컨텍스트를 비운다.
