/** 미구현 메뉴용 준비 중 페이지. */
import { useLocation } from 'react-router-dom'

import { Card, PageHeader } from '@/components/ui'
import { menusForType } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

export function PlaceholderPage() {
  const { pathname } = useLocation()
  const { current } = useCurrentWorkspace()
  const menu = current ? menusForType(current.type).find((m) => m.path === pathname) : undefined
  const label = menu?.label ?? '화면'
  const upcoming = menu?.upcoming

  return (
    <>
      <PageHeader title={label} description={upcoming ? '향후 단계에서 개발 예정인 기능입니다.' : '다음 단계(3단계-5B)에서 구현 예정입니다.'} />
      <Card className="flex flex-col items-center justify-center py-16 text-center">
        <p className="text-4xl">🚧</p>
        <p className="mt-3 text-base font-medium text-slate-700">준비 중입니다</p>
        <p className="mt-1 text-sm text-slate-400">
          {upcoming ? '이 기능은 향후 단계에서 제공될 예정입니다.' : '이 업무 화면은 다음 단계에서 구현됩니다.'}
        </p>
      </Card>
    </>
  )
}
