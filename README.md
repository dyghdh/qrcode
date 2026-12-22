# QR 출석 체크 시스템

Flask + SQLite 기반의 간단한 QR 출석 체크 웹 애플리케이션입니다.

## 주요 기능

- **동적 체크인 URL**: `BASE_URL` 환경변수 또는 현재 요청 호스트를 자동으로 사용합니다.
- **QR 유효시간(서명 토큰)**: 선택적으로 만료 시간(`ttl_minutes`)을 설정해 HMAC-SHA256 서명이 포함된 QR을 발급합니다.
- **모바일 체크인 페이지**: QR 스캔 시 HTML 체크인 화면이 열리며, JSON 요청 시 API 응답으로 동작합니다.
- **중복 출석 방지 & 타임스탬프**: `(event_id, attendee)` 유니크 제약과 UTC 체크인 시각을 저장합니다.
- **이벤트 필터·요약·CSV 내보내기**: 이벤트별 조회, 기록 삭제, UTF-8 BOM CSV 다운로드를 지원합니다.

## 설치 및 실행

```bash
pip install -r requirements.txt
python app.py
```

환경변수 (선택):

- `BASE_URL`: QR에 넣을 외부 접속 주소 (예: `https://attendance.example.com`)
- `SECRET_KEY`: QR 서명용 비밀키 (운영 환경에서는 고정 값 권장)
- `DB_PATH`: SQLite 파일 경로 (기본값: `attendance.db`)
- `HOST` / `PORT` / `FLASK_DEBUG`: 서버 바인딩 및 디버그 설정

## 단일 QR 생성 CLI

```bash
python generate_qr_code.py --event-id seminar-2026 --base-url https://example.com -o seminar.png
```

## 테스트

```bash
python -m unittest discover -s tests
```
