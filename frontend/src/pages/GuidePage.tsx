import { Link } from 'react-router-dom'

import { useAuthStore } from '@/stores/useAuthStore'

interface Section {
  id: string
  title: string
  body: React.ReactNode
}

function P({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return <p className={`mt-2 text-sm leading-relaxed text-slate-600 ${className}`}>{children}</p>
}
function Ul({ items }: { items: string[] }) {
  return (
    <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-slate-600">
      {items.map((i) => <li key={i}>{i}</li>)}
    </ul>
  )
}
function Term({ term, desc }: { term: string; desc: string }) {
  return (
    <p className="mt-2 text-sm text-slate-600">
      <span className="font-medium text-slate-800">{term}</span> — {desc}
    </p>
  )
}

const SECTIONS: Section[] = [
  {
    id: 'overview',
    title: '1. 서비스 개요',
    body: (
      <>
        <P>AI ERP Platform은 개인·개인사업자·기업의 업무를 하나의 워크스페이스 구조로 관리하는 서비스입니다. 자연어 AI 비서로 조회하고, 등록은 AI 제안 + 사용자 승인 방식으로 안전하게 자동화합니다.</P>
        <Ul items={[
          '개인: 계좌·수입지출·일정·할 일·문서 관리',
          '개인사업자: 거래처·상품·매출·매입·미수금·재고·경비 관리',
          '기업: 구성원·권한 관리와 승인 기반 업무 자동화',
        ]} />
      </>
    ),
  },
  {
    id: 'signup',
    title: '2. 회원가입',
    body: (
      <>
        <P>로그인 화면에서 “회원가입”을 선택하고 이메일·비밀번호·이름을 입력합니다. 가입과 함께 기본 워크스페이스가 자동으로 만들어집니다.</P>
        <Ul items={[
          '비밀번호는 안전한 형식이 필요합니다 — 형식이 맞지 않으면 화면에 안내가 표시됩니다',
          '가입 시 워크스페이스 유형(개인/개인사업자/기업)을 선택할 수 있으며 나중에 추가로 만들 수 있습니다',
          '이미 사용 중인 이메일이면 가입할 수 없습니다',
        ]} />
      </>
    ),
  },
  {
    id: 'login',
    title: '3. 로그인 및 로그아웃',
    body: (
      <>
        <P>이메일과 비밀번호로 로그인합니다. 로그인 상태는 브라우저에 유지되며, 로그아웃은 설정 메뉴에서 할 수 있습니다. 로그아웃하면 기존 로그인 토큰이 모두 무효화되어 다른 기기에서도 접속이 해제됩니다.</P>
      </>
    ),
  },
  {
    id: 'password',
    title: '4. 비밀번호 변경',
    body: (
      <>
        <P>설정 메뉴에서 현재 비밀번호를 확인한 후 새 비밀번호로 변경할 수 있습니다. 변경 후에는 보안을 위해 모든 기기에서 다시 로그인해야 합니다.</P>
        <P>비밀번호 재설정(분실 시) 기능은 준비 중입니다.</P>
      </>
    ),
  },
  {
    id: 'demo',
    title: '5. 데모 체험 방법',
    body: (
      <>
        <P>홈페이지 또는 로그인 화면의 데모 버튼(개인/개인사업자/기업)을 누르면 별도 입력 없이 체험이 시작됩니다.</P>
        <Ul items={[
          '데모는 24시간 동안 유효하며 이후 자동으로 만료됩니다',
          '방문자마다 분리된 환경이 만들어지므로 다른 사람의 체험 데이터와 섞이지 않습니다',
          '데모에서는 파일 업로드 5개, AI 질문 30회까지 사용할 수 있습니다',
          '구성원 초대 등 일부 기능은 데모에서 제한되며, 회원가입하면 모두 사용할 수 있습니다',
          '모든 데이터는 가상 샘플이며 화면에 “(샘플)” 표시가 붙습니다',
        ]} />
      </>
    ),
  },
  {
    id: 'workspace',
    title: '6. 워크스페이스의 개념',
    body: (
      <>
        <P>워크스페이스는 데이터가 완전히 분리되는 독립 업무 공간입니다. 개인 가계부용, 사업용, 회사용을 각각 만들 수 있고, 워크스페이스 간 데이터는 서로 보이지 않습니다.</P>
        <P>화면 상단의 워크스페이스 선택기로 전환하며, “워크스페이스” 메뉴에서 새로 만들거나 설정을 변경합니다.</P>
        <Term term="개인(PERSONAL)" desc="개인 금융·일정 중심. 거래처·매출 메뉴가 없습니다" />
        <Term term="개인사업자(SOLE_PROPRIETOR)" desc="사업 업무 중심. 거래처·매출·매입·재고·경비를 사용합니다" />
        <Term term="기업(COMPANY)" desc="사업 업무 + 구성원 초대와 권한 관리를 사용합니다" />
      </>
    ),
  },
  {
    id: 'dashboard',
    title: '7. 홈 화면 읽는 방법',
    body: (
      <>
        <P>로그인 후 첫 화면(홈)에는 현재 워크스페이스의 핵심 현황이 카드로 표시됩니다.</P>
        <Ul items={[
          '개인: 계좌 잔액·최근 거래·다가오는 일정·할 일·최근 문서',
          '사업자/기업: 매출 현황·미수금·입고 예정·재고 요약',
          '카드를 누르면 해당 메뉴로 바로 이동합니다',
        ]} />
      </>
    ),
  },
  {
    id: 'personal-menu',
    title: '8. 개인 메뉴 사용법',
    body: (
      <>
        <Term term="계좌" desc="통장·카드·현금 등 자산 계좌를 등록합니다. 초기 잔액을 입력하면 이후 거래에 따라 잔액이 계산됩니다" />
        <Term term="수입·지출" desc="거래를 등록하면 계좌 잔액에 반영됩니다. 카테고리를 지정하면 분석에서 집계됩니다" />
        <Term term="분석" desc="월별 수입·지출 비교와 카테고리별 지출을 차트로 확인합니다" />
        <Term term="일정" desc="날짜·시간을 지정해 일정을 등록합니다" />
        <Term term="할 일" desc="할 일을 등록하고 완료 처리합니다. 우선순위를 지정할 수 있습니다" />
        <Term term="문서" desc="영수증 등 문서 파일을 올려 보관하고 OCR로 내용을 인식합니다" />
        <P>사용 순서 예시: 계좌 등록 → 수입·지출 등록 → 분석에서 월간 현황 확인</P>
      </>
    ),
  },
  {
    id: 'business-menu',
    title: '9. 사업자·기업 메뉴 사용법',
    body: (
      <>
        <Term term="거래처" desc="매출처(고객)와 매입처(공급처)를 등록합니다. 업체명·대표·연락처를 관리합니다" />
        <Term term="상품" desc="판매·구매하는 품목을 등록합니다. SKU(품목 코드)는 중복될 수 없습니다" />
        <Term term="매출" desc="고객에게 판매한 내역을 등록합니다. 확정하면 출고·입금 처리로 이어집니다" />
        <Term term="미수금" desc="아직 받지 못한 대금입니다. 부분 입금을 등록하면 미수금이 줄어듭니다" />
        <Term term="부분 입금" desc="대금 전액이 아닌 일부만 받았을 때 그 금액만큼만 입금 처리하는 것입니다" />
        <Term term="매입" desc="공급처에서 구매한 내역을 등록합니다. 입고 처리하면 재고가 늘어납니다" />
        <Term term="부분 입고" desc="주문한 수량 중 일부만 먼저 들어왔을 때 그 수량만큼만 입고 처리하는 것입니다" />
        <Term term="재고" desc="상품별 현재 보유 수량입니다. 매입 입고 시 늘고 매출 출고 시 줄어듭니다" />
        <Term term="경비" desc="사업상 지출한 비용을 카테고리별로 기록합니다" />
        <P>업무 흐름 예시: 거래처 등록 → 상품 등록 → 매입 등록 → 입고 → 재고 증가 → 매출 등록 → 출고 → 부분 입금 → 미수금 확인</P>
      </>
    ),
  },
  {
    id: 'ai',
    title: '10. AI 비서 사용법',
    body: (
      <>
        <P>“AI 비서” 메뉴에서 대화를 시작합니다. 자연어로 질문하면 업무 데이터를 조회하거나 등록을 제안합니다.</P>
        <P className="font-medium text-slate-700">조회 예시</P>
        <Ul items={[
          '이번 달 매출은 얼마인가요?',
          '현재 미수금은 얼마인가요?',
          '현재 재고 현황을 알려주세요',
          '이번 달 수입과 지출을 비교해주세요',
          '계좌 잔액을 알려주세요',
          '오늘 해야 할 일을 알려주세요',
        ]} />
        <P className="font-medium text-slate-700">등록 제안 예시</P>
        <Ul items={[
          '테스트상사라는 거래처를 등록해주세요',
          '내일 오후 3시에 회의 일정을 등록해주세요',
        ]} />
        <P>등록 제안이 나오면 내용을 확인하고 “승인”을 눌러야만 실제로 등록됩니다. 거절하면 아무 일도 일어나지 않습니다. 정보가 부족하면 AI가 무엇이 필요한지 다시 물어봅니다.</P>
        <P>주의: AI 답변의 수치는 실제 워크스페이스 데이터 기준이지만, 외부 AI 서비스에는 실제 데이터가 전송되지 않습니다(명령 구조만 가명화하여 사용).</P>
      </>
    ),
  },
  {
    id: 'ocr',
    title: '11. OCR 문서 처리',
    body: (
      <>
        <Term term="OCR" desc="이미지·PDF 속 글자를 컴퓨터가 읽어 텍스트로 바꾸는 기술입니다" />
        <P>문서 메뉴에서 영수증·세금계산서 이미지(png/jpg) 또는 PDF를 업로드하고 OCR을 실행하면 내용이 인식됩니다. 인식 결과를 확인한 뒤 문서 등록 제안을 승인하면 ERP 데이터로 반영됩니다.</P>
        <Ul items={[
          '지원 형식: png·jpg·jpeg·pdf, 파일당 최대 20MB',
          '한국어·영어를 인식합니다 — 선명한 이미지일수록 정확합니다',
          'PDF 미리보기는 보안상 지원하지 않으며 다운로드로 확인합니다',
        ]} />
      </>
    ),
  },
  {
    id: 'files',
    title: '12. 파일 업로드 및 다운로드',
    body: (
      <>
        <P>문서 메뉴에서 파일을 업로드하고 목록에서 다운로드·미리보기·삭제할 수 있습니다. 파일은 Cloudflare R2 저장소에 안전하게 보관되며 같은 워크스페이스 구성원만 접근할 수 있습니다.</P>
        <P>OCR 처리된 문서의 원본은 증빙 보호를 위해 삭제가 제한됩니다.</P>
      </>
    ),
  },
  {
    id: 'approval',
    title: '13. 사용자 승인 기반 자동화',
    body: (
      <>
        <P>AI가 만든 등록 제안은 “승인·거절” 버튼과 함께 표시됩니다.</P>
        <Ul items={[
          '승인 전에는 어떤 데이터도 변경되지 않습니다',
          '승인하면 서버가 실제 등록을 실행하고 결과를 보여줍니다',
          '같은 제안을 두 번 실행해도 중복 등록되지 않습니다(멱등성)',
          '거절한 제안은 실행되지 않습니다',
        ]} />
      </>
    ),
  },
  {
    id: 'members',
    title: '14. 구성원 및 권한 관리(기업)',
    body: (
      <>
        <P>기업 워크스페이스 설정에서 구성원을 이메일로 초대할 수 있습니다. 초대 링크를 받은 사람은 가입 후 수락하여 참여합니다.</P>
        <Term term="owner" desc="모든 권한 — 워크스페이스 관리·삭제 가능" />
        <Term term="admin" desc="구성원 초대·데이터 관리 가능" />
        <Term term="member" desc="데이터 조회·등록 가능" />
        <Term term="viewer" desc="조회만 가능" />
      </>
    ),
  },
  {
    id: 'notifications',
    title: '15. 알림 확인',
    body: <P>알림 메뉴에서 승인 대기·처리 결과 등 시스템 알림을 확인합니다.</P>,
  },
  {
    id: 'faq',
    title: '16. 자주 묻는 질문·오류 해결',
    body: (
      <>
        <Term term="화면이 느리게 열려요" desc="무료 서버는 사용이 없으면 절전 상태가 되어 첫 접속에 최대 1분 정도 걸립니다. 이후에는 정상 속도입니다" />
        <Term term="AI가 응답하지 않아요" desc="외부 AI 호출 한도 초과 시 안전한 내부 처리로 대체됩니다. 잠시 후 다시 시도해주세요" />
        <Term term="파일이 업로드되지 않아요" desc="형식(png/jpg/pdf)과 크기(20MB)를 확인해주세요. 데모는 5개까지입니다" />
        <Term term="데모가 갑자기 종료됐어요" desc="데모는 24시간 후 만료됩니다. 홈페이지에서 새 데모를 시작하거나 회원가입해주세요" />
        <Term term="삭제가 안 돼요" desc="OCR 처리된 문서 등 다른 데이터가 참조 중인 파일은 증빙 보호를 위해 삭제가 제한됩니다" />
      </>
    ),
  },
  {
    id: 'security',
    title: '17. 보안 및 사용 시 주의사항',
    body: (
      <>
        <Ul items={[
          '비밀번호는 타인과 공유하지 마세요',
          '실제 민감한 개인정보·기업 비밀 문서의 업로드는 신중하게 결정하세요',
          '워크스페이스 외부 사용자는 데이터를 볼 수 없습니다',
          '외부 AI에는 실제 데이터가 전송되지 않지만, 명령의 구조(가명화된 형태)는 의도 분석에 사용됩니다',
          '이 서비스는 포트폴리오 프로젝트로 운영되며 중요한 실무 데이터의 유일한 보관소로 사용하지 마세요',
        ]} />
      </>
    ),
  },
]

/** 사이트 내 사용자 가이드 — 비로그인 접근 가능. */
export function GuidePage() {
  const { accessToken } = useAuthStore()
  return (
    <div className="min-h-screen bg-white">
      <header className="sticky top-0 z-10 border-b bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
          <Link to={accessToken ? '/app' : '/'} className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-sm font-bold text-white">AI</span>
            <span className="font-semibold text-slate-800">사용자 가이드</span>
          </Link>
          <Link
            to={accessToken ? '/app' : '/login'}
            className="rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            {accessToken ? '앱으로 돌아가기' : '시작하기'}
          </Link>
        </div>
      </header>
      <div className="mx-auto flex max-w-5xl gap-8 px-4 py-8">
        {/* 목차 */}
        <nav className="hidden w-52 shrink-0 md:block" aria-label="가이드 목차">
          <div className="sticky top-20 space-y-1 text-sm">
            {SECTIONS.map((s) => (
              <a key={s.id} href={`#${s.id}`} className="block rounded px-2 py-1.5 text-slate-600 hover:bg-slate-100 hover:text-blue-600">
                {s.title}
              </a>
            ))}
          </div>
        </nav>
        {/* 본문 */}
        <main className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold text-slate-800">AI ERP Platform 사용자 가이드</h1>
          <p className="mt-2 text-sm text-slate-500">
            처음 사용하는 분도 따라 할 수 있도록 실제 화면 기준으로 작성되었습니다. 준비 중인 기능은 표시되어 있습니다.
          </p>
          <div className="mt-8 space-y-10">
            {SECTIONS.map((s) => (
              <section key={s.id} id={s.id} className="scroll-mt-20">
                <h2 className="border-b pb-2 text-lg font-semibold text-slate-800">{s.title}</h2>
                <div className="pt-2">{s.body}</div>
              </section>
            ))}
          </div>
        </main>
      </div>
    </div>
  )
}
