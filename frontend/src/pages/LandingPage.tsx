import { Link, Navigate } from 'react-router-dom'

import { DemoButtons } from '@/components/DemoButtons'
import { useAuthStore } from '@/stores/useAuthStore'

/** 서비스 소개 홈페이지 — 비로그인 최초 접속 화면.
 * 실제 구현된 기능만 소개하며 확인되지 않은 수치·후기·실적은 표시하지 않는다. */
export function LandingPage() {
  const { accessToken, user } = useAuthStore()
  if (accessToken && user) return <Navigate to="/app" replace />

  return (
    <div className="min-h-screen bg-white text-slate-800">
      {/* 상단 내비게이션 */}
      <header className="sticky top-0 z-10 border-b bg-white/90 backdrop-blur">
        <nav className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3" aria-label="주요 메뉴">
          <Link to="/" className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-sm font-bold text-white">AI</span>
            <span className="text-lg font-semibold">AI ERP Platform</span>
          </Link>
          <div className="hidden items-center gap-5 text-sm text-slate-600 md:flex">
            <a href="#intro" className="hover:text-blue-600">서비스 소개</a>
            <a href="#features" className="hover:text-blue-600">주요 기능</a>
            <a href="#users" className="hover:text-blue-600">사용자별 기능</a>
            <Link to="/guide" className="hover:text-blue-600">사용 가이드</Link>
            <a href="#faq" className="hover:text-blue-600">자주 묻는 질문</a>
          </div>
          <div className="flex items-center gap-2">
            <Link to="/login" className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100">
              로그인
            </Link>
            <Link to="/login?mode=register" className="rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700">
              회원가입
            </Link>
          </div>
        </nav>
      </header>

      {/* 히어로 — 서비스 한 줄 소개 + 데모 */}
      <section id="intro" className="bg-gradient-to-b from-blue-50 to-white">
        <div className="mx-auto max-w-6xl px-4 py-16 text-center">
          <h1 className="text-3xl font-bold leading-tight md:text-4xl">
            AI 비서와 함께하는
            <br />
            개인·사업자·기업을 위한 업무 관리 플랫폼
          </h1>
          <p className="mx-auto mt-4 max-w-2xl text-slate-600">
            자연어로 물으면 업무 데이터를 조회하고, 등록이 필요하면 AI가 제안하고 사용자가 승인하는
            안전한 업무 자동화 ERP입니다. 회원가입 없이 지금 바로 체험할 수 있습니다.
          </p>
          <div className="mx-auto mt-8 max-w-3xl">
            <p className="mb-3 text-sm font-medium text-slate-500">원클릭 데모 체험 — 가상 데이터로 실제 기능을 바로 사용해 볼 수 있습니다</p>
            <DemoButtons />
          </div>
          <p className="mt-4 text-xs text-slate-400">
            데모는 방문자별로 분리된 가상 환경에서 24시간 동안 제공되며 실제 데이터가 아닌 샘플 데이터를 사용합니다
          </p>
        </div>
      </section>

      {/* 개발 목적·해결하는 문제 */}
      <section className="border-t">
        <div className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-center text-2xl font-bold">왜 만들었나요?</h2>
          <div className="mt-8 grid gap-6 md:grid-cols-2">
            <div className="rounded-xl border bg-slate-50 p-6">
              <h3 className="font-semibold text-slate-700">기존 업무 방식의 문제</h3>
              <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-slate-600">
                <li>매출·미수금·재고를 확인하려면 여러 화면과 메뉴를 직접 찾아다녀야 합니다</li>
                <li>반복적인 거래처·매출·지출 등록에 많은 시간이 소모됩니다</li>
                <li>영수증·세금계산서를 수기로 다시 입력하며 오류가 발생합니다</li>
                <li>자동화 도구는 실수로 잘못된 데이터가 등록될 위험이 있습니다</li>
                <li>개인 가계부와 사업 업무를 따로 관리하느라 흩어져 있습니다</li>
              </ul>
            </div>
            <div className="rounded-xl border border-blue-200 bg-blue-50 p-6">
              <h3 className="font-semibold text-blue-800">이 서비스의 해결 방법</h3>
              <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-blue-900">
                <li>“이번 달 매출 얼마야?”처럼 자연어로 물으면 바로 조회합니다</li>
                <li>AI가 등록을 제안하면 내용을 확인하고 승인할 때만 실제 반영됩니다</li>
                <li>문서를 올리면 OCR이 글자를 인식하고 등록을 제안합니다</li>
                <li>승인 전에는 어떤 데이터도 변경되지 않습니다 — 실행은 항상 사용자 통제 아래에 있습니다</li>
                <li>개인 생활 관리와 사업 업무를 하나의 워크스페이스 구조로 관리합니다</li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* 주요 기능 */}
      <section id="features" className="border-t bg-slate-50">
        <div className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-center text-2xl font-bold">주요 기능</h2>
          <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { t: 'AI 업무 비서', d: '자연어 질문으로 매출·미수금·재고·수입지출을 조회하고, 거래처·일정 등록을 제안받습니다. 실제 데이터는 서버 안에서만 처리됩니다.' },
              { t: '승인 기반 자동화', d: 'AI가 작성한 등록 제안은 반드시 사용자 승인 후에만 실행됩니다. 중복 실행 방지와 실행 이력이 유지됩니다.' },
              { t: 'OCR 문서 처리', d: '영수증·세금계산서 이미지와 PDF를 올리면 한국어 OCR이 내용을 인식하고 문서 등록을 도와줍니다.' },
              { t: '영속적 파일 저장', d: 'Cloudflare R2 객체 저장소에 파일이 안전하게 보관되어 서버 재시작·재배포 후에도 유지됩니다.' },
              { t: '워크스페이스 격리', d: '개인·사업자·기업 워크스페이스별로 데이터가 완전히 분리되고 구성원 권한(owner/admin/member/viewer)이 적용됩니다.' },
              { t: '매출·매입·재고', d: '거래처·상품·매출·매입·부분 입금·부분 입고·재고와 미수금을 업무 흐름에 맞게 관리합니다.' },
              { t: '개인 금융·일정', d: '계좌·수입지출·카테고리 분석·일정·할 일·개인 문서를 한곳에서 관리합니다.' },
              { t: '데이터 보안', d: '외부 AI에는 가명화된 명령 구조만 전달하고 실제 거래처명·금액·문서 원문은 서버 안에서만 처리합니다.' },
            ].map((f) => (
              <div key={f.t} className="rounded-xl border bg-white p-5 shadow-sm">
                <h3 className="font-semibold text-slate-800">{f.t}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{f.d}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 사용자별 기능 */}
      <section id="users" className="border-t">
        <div className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-center text-2xl font-bold">사용자별 기능</h2>
          <div className="mt-8 grid gap-6 md:grid-cols-3">
            <div className="rounded-xl border p-6">
              <h3 className="text-lg font-semibold text-blue-700">개인</h3>
              <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-slate-600">
                <li>계좌 및 자산 관리</li>
                <li>수입·지출 등록과 카테고리 분석</li>
                <li>일정 및 할 일 관리</li>
                <li>영수증·문서 보관과 OCR</li>
                <li>AI 비서로 자연어 조회·등록</li>
              </ul>
            </div>
            <div className="rounded-xl border p-6">
              <h3 className="text-lg font-semibold text-blue-700">개인사업자</h3>
              <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-slate-600">
                <li>거래처·상품 관리</li>
                <li>매출·매입 등록과 부분 입금·부분 입고</li>
                <li>미수금·재고 현황 조회</li>
                <li>경비 관리와 증빙 문서 OCR</li>
                <li>AI 업무 자동화로 반복 등록 절감</li>
              </ul>
            </div>
            <div className="rounded-xl border p-6">
              <h3 className="text-lg font-semibold text-blue-700">기업</h3>
              <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-slate-600">
                <li>기업 워크스페이스와 구성원 초대</li>
                <li>역할 기반 권한(owner/admin/member/viewer)</li>
                <li>매출·매입·재고·미수금 관리</li>
                <li>승인 기반 업무 자동화와 실행 이력</li>
                <li>외부 ERP 연동 API(토큰 인증)</li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* 사용 흐름 */}
      <section className="border-t bg-slate-50">
        <div className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-center text-2xl font-bold">이렇게 사용합니다</h2>
          <div className="mt-8 grid gap-4 md:grid-cols-3">
            {[
              { n: '1', t: '데모 체험 또는 회원가입', d: '버튼 하나로 가상 데이터가 준비된 체험 환경에 들어가거나, 이메일로 가입해 내 워크스페이스를 만듭니다.' },
              { n: '2', t: '업무 데이터 관리', d: '거래처·상품·매출·수입지출을 등록하거나 문서를 올려 OCR로 입력을 줄입니다.' },
              { n: '3', t: 'AI 비서에게 질문·승인', d: '“현재 미수금은 얼마야?”라고 묻고, 등록 제안은 내용을 확인한 뒤 승인하면 실제로 반영됩니다.' },
            ].map((s) => (
              <div key={s.n} className="rounded-xl border bg-white p-6">
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-blue-600 text-sm font-bold text-white">{s.n}</span>
                <h3 className="mt-3 font-semibold">{s.t}</h3>
                <p className="mt-2 text-sm text-slate-600">{s.d}</p>
              </div>
            ))}
          </div>
          <div className="mt-8 text-center">
            <Link to="/guide" className="text-sm font-medium text-blue-600 hover:underline">
              사용자 가이드에서 자세한 사용 방법 보기 →
            </Link>
          </div>
        </div>
      </section>

      {/* 자주 묻는 질문 */}
      <section id="faq" className="border-t">
        <div className="mx-auto max-w-4xl px-4 py-14">
          <h2 className="text-center text-2xl font-bold">자주 묻는 질문</h2>
          <div className="mt-8 space-y-4">
            {[
              { q: '회원가입 없이 사용해 볼 수 있나요?', a: '네. 상단의 데모 체험 버튼을 누르면 별도 입력 없이 가상 데이터가 준비된 환경에서 실제 기능을 사용해 볼 수 있습니다. 데모는 24시간 후 만료되며 방문자마다 분리된 환경이 제공됩니다.' },
              { q: 'AI가 제 멋대로 데이터를 등록하지는 않나요?', a: '아니요. AI는 조회와 등록 “제안”만 합니다. 제안 내용을 사용자가 직접 확인하고 승인해야만 실제 데이터가 변경되며, 승인 전에는 아무것도 바뀌지 않습니다.' },
              { q: '제 업무 데이터가 외부 AI 서비스로 전송되나요?', a: '실제 거래처명·금액·문서 내용·대화 기록은 외부로 보내지 않습니다. 명령의 구조만 가명화하여 의도 분석에 사용하고, 데이터 조회와 답변 작성은 서버 안에서 처리합니다.' },
              { q: '올린 파일은 안전하게 보관되나요?', a: '파일은 Cloudflare R2 객체 저장소에 보관되며 공개 접근은 차단되어 있습니다. 본인 워크스페이스 구성원만 접근할 수 있고 서버 재배포 후에도 유지됩니다.' },
              { q: '무료인가요?', a: '현재 이 서비스는 포트폴리오·데모 목적으로 운영되는 프로젝트입니다. 파일 용량과 AI 사용량에 자체 제한이 적용되어 있습니다.' },
              { q: '모바일에서도 사용할 수 있나요?', a: '네. 화면 크기에 맞게 반응형으로 표시됩니다. 다만 데스크톱 환경에서 가장 편리하게 사용할 수 있습니다.' },
            ].map((f) => (
              <details key={f.q} className="rounded-xl border bg-white p-4 open:bg-slate-50">
                <summary className="cursor-pointer font-medium text-slate-800">{f.q}</summary>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{f.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      {/* 하단 — 운영 안내 */}
      <footer className="border-t bg-slate-900 text-slate-300">
        <div className="mx-auto max-w-6xl px-4 py-10">
          <div className="flex flex-col items-start justify-between gap-6 md:flex-row md:items-center">
            <div>
              <p className="font-semibold text-white">AI ERP Platform</p>
              <p className="mt-1 text-sm">AI 비서와 승인 기반 자동화를 결합한 업무 관리 플랫폼 — 포트폴리오 프로젝트로 운영 중입니다.</p>
              <p className="mt-1 text-xs text-slate-400">
                무료 인프라에서 운영되어 첫 접속 시 서버 준비에 최대 1분 정도 걸릴 수 있습니다. 문의는 저장소 이슈를 이용해주세요.
              </p>
            </div>
            <div className="flex gap-3">
              <Link to="/login" className="rounded-lg border border-slate-600 px-4 py-2 text-sm hover:bg-slate-800">로그인</Link>
              <Link to="/login?mode=register" className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700">회원가입</Link>
            </div>
          </div>
        </div>
      </footer>
    </div>
  )
}
