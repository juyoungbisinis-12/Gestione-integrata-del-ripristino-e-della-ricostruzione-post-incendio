# 작업별 검증 스크립트

프로젝트 루트에서 실행합니다. `T-08` 이후 스크립트는 환경변수 `WF_RESTORATION_DB`로
임시 SQLite DB를 사용하므로 운영 DB(`app/data/restoration.db`)를 변경하지 않습니다.

```powershell
uv run python tests/verify_t11_e2e.py   # PRD AC-01 ~ AC-08 통합 검증
uv run python tests/verify_t04.py       # 작업별 검증 (t04 ~ t10)
uv run python tests/verify_t12_partial_save.py  # 부분 저장 원칙 (AC-09)
uv run python tests/verify_t13_records.py       # 전문가 복원·복구 기록 탭 (AC-10, 구 S-07)
uv run python tests/verify_t14_event_register.py      # 산불 발생 등록 S-08 (AC-11)
uv run python tests/verify_t15_event_correction.py    # 근거 기반 정정 (AC-12)
uv run python tests/verify_t16_no_translate.py        # 자동 번역 차단 (AC-13, 서비스 실행 중이어야 함)
uv run python tests/verify_t17_unified_view.py        # 산불 발생 · 복원·복구 현황 탭 통합·진행도 지도·메뉴 묶음
uv run python tests/verify_t20_auth_shortcuts.py      # 인증 완료 화면 정보 입력 바로가기 4개
uv run python tests/verify_t21_input_stepper.py       # 상단 Stepper 입력 화면 전용 4단계(00 산불정보입력)
uv run python tests/verify_t22_brand_logo.py          # 상단 메뉴바 브랜드 로고·파일 위치·대체 표시
uv run python tests/verify_t23_home.py                # 홈 화면 S-00 (AC-14) + 홈 요소 전부 연결 (T-26)
uv run python tests/verify_t24_org_auth_wording.py   # 기관 인증 문구
uv run python tests/verify_t25_topbar.py              # 공통 상단 메뉴바·사이드바 제거 (t18·t19 통합)
```

`T-17` 이후 지도(구 `S-02`)와 복원·복구 기록 조회(구 `S-07`)는 「산불 발생 · 복원·복구 현황」(`S-01`)의 탭입니다.
스크립트에서는 `at.session_state["home_tab"] = "<탭 이름>"`으로 탭을 엽니다.

각 스크립트는 마지막 줄에 `ALL ... CHECKS PASSED`를 출력하면 통과입니다.
`missing ScriptRunContext` 경고는 Streamlit 테스트 모드에서 나오는 정상 메시지입니다.

- T-25 이후 사이드바가 없다. `click_nav(at, "nav_S-xx")`는 예전 메뉴 키를 상단 메뉴바 버튼(`top_home`·`top_status_*`·`top_S-xx`·`top_login`)으로 바꿔 누른다.
- 첫 화면은 홈(S-00)이다. 기존 검증은 `tests/_nav.py`의 `open_app()`으로 `S-01`에서 시작하고, 홈 자체는 `verify_t23_home.py`가 검증한다.
