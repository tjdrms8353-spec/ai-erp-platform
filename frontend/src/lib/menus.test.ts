/** 메뉴 구성 유틸 — 유형별 메뉴, 모듈 필터, 역할 비교. */
import { describe, expect, it } from 'vitest'

import { menusForType, roleAtLeast, visibleMenus, TYPE_LABELS, ROLE_LABELS } from './menus'

describe('menusForType', () => {
  it('PERSONAL 메뉴에는 개인 관리 메뉴가 포함된다', () => {
    const menus = menusForType('PERSONAL')
    const labels = menus.map((m) => m.label)
    expect(labels).toContain('홈')
    expect(labels).toContain('계좌 관리')
    expect(labels).toContain('수입·지출 관리')
    expect(labels).toContain('카테고리 관리')
    expect(labels).toContain('일정 관리')
    expect(labels).toContain('할 일 관리')
    expect(labels).toContain('개인 문서함')
    expect(labels).toContain('설정')
    // 기업용 메뉴는 없어야 함
    expect(labels).not.toContain('거래처 관리')
    expect(labels).not.toContain('매출 관리')
  })

  it('SOLE_PROPRIETOR 메뉴에는 기업 업무 메뉴가 포함된다', () => {
    const labels = menusForType('SOLE_PROPRIETOR').map((m) => m.label)
    expect(labels).toContain('거래처 관리')
    expect(labels).toContain('상품 관리')
    expect(labels).toContain('매출 관리')
    expect(labels).toContain('수금·미수금 관리')
    expect(labels).toContain('매입·발주 관리')
    expect(labels).toContain('재고 관리')
    expect(labels).toContain('경비 관리')
    expect(labels).not.toContain('계좌 관리')
  })

  it('COMPANY 메뉴는 SOLE_PROPRIETOR와 동일한 기업 메뉴 구성이다', () => {
    expect(menusForType('COMPANY').map((m) => m.label))
      .toEqual(menusForType('SOLE_PROPRIETOR').map((m) => m.label))
  })

  it('AI 업무 비서와 AI 문서 분석은 구현됐고 AI 비서는 ai_assistant 모듈을 사용한다', () => {
    for (const type of ['PERSONAL', 'COMPANY'] as const) {
      const menus = menusForType(type)
      const assistant = menus.find((m) => m.label === 'AI 업무 비서')
      const docs = menus.find((m) => m.label === 'AI 문서 분석')
      expect(assistant?.upcoming).not.toBe(true) // 5단계-1/2 실제 화면 구현
      expect(assistant?.module).toBe('ai_assistant')
      expect(docs).toBeDefined()
      expect(docs?.upcoming).not.toBe(true) // 4단계-6A 실제 화면 구현
    }
  })

  it('모든 메뉴 경로는 /app 하위다', () => {
    for (const type of ['PERSONAL', 'COMPANY'] as const) {
      for (const m of menusForType(type)) {
        expect(m.path.startsWith('/app')).toBe(true)
      }
    }
  })
})

describe('visibleMenus', () => {
  it('비활성 모듈의 메뉴는 숨긴다', () => {
    const menus = menusForType('PERSONAL')
    const visible = visibleMenus(menus, ['accounts', 'transactions'])
    const labels = visible.map((m) => m.label)
    expect(labels).toContain('계좌 관리')
    expect(labels).toContain('수입·지출 관리')
    expect(labels).not.toContain('일정 관리')
    expect(labels).not.toContain('할 일 관리')
  })

  it('모듈 없는 메뉴(홈·설정)는 항상 표시된다', () => {
    const visible = visibleMenus(menusForType('PERSONAL'), [])
    const labels = visible.map((m) => m.label)
    expect(labels).toContain('홈')
    expect(labels).toContain('설정')
  })

  it('모든 모듈 활성 시 전체 메뉴가 보인다', () => {
    const menus = menusForType('COMPANY')
    const allModules = menus.filter((m) => m.module).map((m) => m.module!)
    const visible = visibleMenus(menus, allModules)
    expect(visible.length).toBe(menus.length)
  })
})

describe('roleAtLeast', () => {
  it('owner는 모든 역할 이상이다', () => {
    expect(roleAtLeast('owner', 'viewer')).toBe(true)
    expect(roleAtLeast('owner', 'member')).toBe(true)
    expect(roleAtLeast('owner', 'admin')).toBe(true)
    expect(roleAtLeast('owner', 'owner')).toBe(true)
  })

  it('viewer는 member 이상에 미달한다', () => {
    expect(roleAtLeast('viewer', 'member')).toBe(false)
    expect(roleAtLeast('viewer', 'viewer')).toBe(true)
  })

  it('member는 admin 미달, viewer 이상이다', () => {
    expect(roleAtLeast('member', 'admin')).toBe(false)
    expect(roleAtLeast('member', 'member')).toBe(true)
  })
})

describe('라벨', () => {
  it('유형·역할 라벨은 한국어다', () => {
    expect(TYPE_LABELS.PERSONAL).toBe('개인')
    expect(TYPE_LABELS.SOLE_PROPRIETOR).toBe('개인사업자')
    expect(TYPE_LABELS.COMPANY).toBe('기업')
    expect(ROLE_LABELS.owner).toBe('소유자')
    expect(ROLE_LABELS.viewer).toBe('조회 전용')
  })
})
