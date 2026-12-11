# TiDB Cloud 연결 설정 안내 (사용자 수동 작업)

> 프로젝트 전용 DB명: `ai_erp_platform` (ONFIT·dayribbon 등 기존 DB와 완전 분리)
> 무료 티어: TiDB Cloud **Starter**(구 Serverless) — 조직당 최대 5개 무료 인스턴스, 각 5GiB 스토리지 + 월 5천만 RU
> 출처: TiDB Cloud 공식 문서 (2026-11 기준)

## 1. TiDB Cloud 클러스터 생성

1. https://tidbcloud.com 에 로그인(무료 계정, 신용카드 불필요)
2. **Create Cluster** → **Starter(무료)** 선택
3. 리전 선택(한국과 가까운 리전 권장, 예: AWS Tokyo/Seoul)
4. 클러스터 이름 지정 후 생성

> 신규 클라우드 리소스 생성은 사용자가 직접 수행합니다. Devin은 대신 생성하지 않습니다.

## 2. 전용 데이터베이스 생성

클러스터 생성 후 SQL 편집기 또는 mysql 클라이언트로 접속하여:

```sql
CREATE DATABASE ai_erp_platform;
```

> 기본 `test` DB를 사용하지 마세요. 기존 프로젝트 DB와 분리된 전용 DB입니다.

## 3. 접속 정보 확인

1. 클러스터 개요 페이지 우상단 **Connect** 클릭
2. Connection Type: **Public** 선택
3. 표시되는 연결 문자열에서 다음 값 확인:
   - **호스트**(예: `gateway01.<리전>.prod.aws.tidbcloud.com`)
   - **포트**: `4000`
   - **사용자명**
   - **비밀번호**(클러스터 생성 시 설정 또는 Password 재설정)
4. **CA 인증서 다운로드**: Connect 대화상자에서 CA 파일(isrgrootx1.pem 등) 링크 제공
   → 예: `D:\certs\isrgrootx1.pem` 처럼 로컬에 저장

## 4. .env 파일 설정

`backend/.env.example`을 복사해 `backend/.env`를 만들고 다음 항목 입력:

```dotenv
DB_HOST=클러스터-호스트
DB_PORT=4000
DB_NAME=ai_erp_platform
DB_USER=사용자명
DB_PASSWORD=비밀번호
DB_SSL_CA=C:\certs\isrgrootx1.pem
DB_SSL_VERIFY=true
DB_CONNECT_TIMEOUT=10
```

- `DB_HOST`가 설정되면 `DATABASE_URL`(sqlite) 대신 TiDB가 사용됩니다.
- 비밀번호 특수문자(`@`, `:`, `/`, `%`, `+`)는 자동으로 URL 인코딩되므로 원문 그대로 입력하면 됩니다.
- `.env`는 `.gitignore`에 포함되어 커밋되지 않습니다. 접속 정보를 채팅이나 코드에 입력하지 마세요.

## 5. 마이그레이션 적용 (사용자 승인 후)

```bash
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
```

- 적용 전 대상 DB가 신규 `ai_erp_platform`이며 비어 있는지 확인합니다.
- 기존 데이터베이스에는 어떠한 마이그레이션도 실행하지 않습니다.

## 6. TiDB 호환성 검증 항목 (접속 후 검증 예정)

- SQLAlchemy 연결 + TLS 연결
- Alembic 마이그레이션 적용/롤백
- FK / UNIQUE / CHECK 제약조건 실제 강제 여부
- JSON 타입, DateTime(timezone), DECIMAL
- 트랜잭션 및 롤백, 동시 변경 처리
- 잘못된 데이터 입력 시 실제 차단 여부

## 참고: TiDB 동작 특성

- **유휴 커넥션 30분 종료** → 앱은 `pool_recycle=300`으로 설정되어 자동 재연결됩니다.
- **무료 티어 제한**: 동시 커넥션 400, 쿼리당 메모리 256MiB
- TLS 없는 평문 연결은 허용되지 않습니다(공용 엔드포인트).
