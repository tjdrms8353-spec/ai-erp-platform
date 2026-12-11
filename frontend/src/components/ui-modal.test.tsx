/** 공통 Modal 접근성 — 초기 포커스 안전성, Escape, 포커스 트랩/복원, 중첩 모달. */
import { useState } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { Button, ConfirmDialog, Modal } from './ui'

function ConfirmHarness({ onConfirm, onCancel }: { onConfirm: () => void; onCancel: () => void }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>확인 모달 열기</button>
      <ConfirmDialog
        open={open}
        title="실제 업무 등록 확인"
        message="실제 업무 데이터에 반영됩니다."
        confirmLabel="실제 등록 실행"
        danger
        onConfirm={onConfirm}
        onCancel={() => { onCancel(); setOpen(false) }}
      />
    </>
  )
}

describe('공통 Modal 접근성', () => {
  it('dialog 역할과 aria 속성을 제공하고 초기 포커스는 위험한 실행 버튼이 아니다', async () => {
    const onConfirm = vi.fn()
    const onCancel = vi.fn()
    render(<ConfirmHarness onConfirm={onConfirm} onCancel={onCancel} />)

    const opener = screen.getByRole('button', { name: '확인 모달 열기' })
    opener.focus()
    await userEvent.click(opener)

    const dialog = await screen.findByRole('dialog', { name: '실제 업무 등록 확인' })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
    expect(screen.getByRole('button', { name: '취소' })).toHaveFocus()
    expect(screen.getByRole('button', { name: '실제 등록 실행' })).not.toHaveFocus()

    await userEvent.keyboard('{Enter}')
    expect(onConfirm).not.toHaveBeenCalled()
    expect(onCancel).toHaveBeenCalledTimes(1)

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(opener).toHaveFocus()
  })

  it('Escape로 닫히고 모달을 연 버튼으로 포커스가 복원된다', async () => {
    const onCancel = vi.fn()
    render(<ConfirmHarness onConfirm={vi.fn()} onCancel={onCancel} />)
    const opener = screen.getByRole('button', { name: '확인 모달 열기' })
    opener.focus()
    await userEvent.click(opener)
    expect(await screen.findByRole('dialog')).toBeInTheDocument()

    await userEvent.keyboard('{Escape}')
    expect(onCancel).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(opener).toHaveFocus()
  })

  it('Tab과 Shift+Tab 포커스가 모달 내부에 유지된다', async () => {
    function Harness() {
      const [open, setOpen] = useState(false)
      return (
        <>
          <button type="button" onClick={() => setOpen(true)}>모달 열기</button>
          <Modal open={open} title="포커스 확인" onClose={() => setOpen(false)}>
            <div className="space-y-2">
              <input aria-label="첫 입력" />
              <Button>일반 동작</Button>
              <Button variant="secondary">마지막 동작</Button>
            </div>
          </Modal>
        </>
      )
    }
    render(<Harness />)
    await userEvent.click(screen.getByRole('button', { name: '모달 열기' }))
    const dialog = await screen.findByRole('dialog', { name: '포커스 확인' })
    expect(screen.getByLabelText('첫 입력')).toHaveFocus()

    for (let i = 0; i < 7; i += 1) {
      await userEvent.keyboard('{Tab}')
      expect(dialog.contains(document.activeElement)).toBe(true)
    }
    for (let i = 0; i < 7; i += 1) {
      await userEvent.keyboard('{Shift>}{Tab}{/Shift}')
      expect(dialog.contains(document.activeElement)).toBe(true)
    }
  })

  it('중첩 모달에서는 Escape가 가장 위 모달만 닫고 포커스를 부모 모달로 돌려준다', async () => {
    function Harness() {
      const [parentOpen, setParentOpen] = useState(false)
      const [childOpen, setChildOpen] = useState(false)
      return (
        <>
          <button type="button" onClick={() => setParentOpen(true)}>부모 열기</button>
          <Modal open={parentOpen} title="부모 모달" onClose={() => setParentOpen(false)}>
            <button type="button" onClick={() => setChildOpen(true)}>자식 열기</button>
            <Modal open={childOpen} title="자식 모달" onClose={() => setChildOpen(false)}>
              <button type="button">자식 동작</button>
            </Modal>
          </Modal>
        </>
      )
    }
    render(<Harness />)
    const parentOpener = screen.getByRole('button', { name: '부모 열기' })
    await userEvent.click(parentOpener)
    const childOpener = await screen.findByRole('button', { name: '자식 열기' })
    await userEvent.click(childOpener)
    expect(await screen.findByRole('dialog', { name: '자식 모달' })).toBeInTheDocument()

    await userEvent.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog', { name: '자식 모달' })).not.toBeInTheDocument())
    expect(screen.getByRole('dialog', { name: '부모 모달' })).toBeInTheDocument()
    expect(childOpener).toHaveFocus()

    await userEvent.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog', { name: '부모 모달' })).not.toBeInTheDocument())
    expect(parentOpener).toHaveFocus()
  })
})
