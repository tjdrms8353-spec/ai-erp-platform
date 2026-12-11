import { useMutation } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'

import { ApiError } from '@/api/errors'
import { acceptInvite } from '@/api/workspaces'
import { useAuthStore } from '@/stores/useAuthStore'

/** 초대 수락 화면 — 초대 링크(/invite/{token})로 진입, 로그인 상태에서 수락한다. */
export function InviteAcceptPage() {
  const { accessToken } = useAuthStore()
  const { token } = useParams()

  const mut = useMutation({
    mutationFn: () => acceptInvite(accessToken!, token!),
  })

  if (!accessToken) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-8">
        <div className="w-full max-w-md rounded-xl border bg-white p-6 text-center shadow-sm">
          <h1 className="text-lg font-semibold text-slate-800">워크스페이스 초대</h1>
          <p className="mt-2 text-sm text-slate-500">
            초대를 수락하려면 먼저 로그인하거나 회원가입하세요.<br />
            초대받은 이메일과 동일한 계정이어야 합니다.
          </p>
          <Link to="/" className="mt-4 inline-block rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700">
            로그인 / 회원가입
          </Link>
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-8">
      <div className="w-full max-w-md rounded-xl border bg-white p-6 text-center shadow-sm">
        <h1 className="text-lg font-semibold text-slate-800">워크스페이스 초대</h1>
        {mut.isSuccess ? (
          <>
            <p className="mt-3 text-sm text-slate-600">
              <span className="font-medium">{mut.data.workspace_name}</span> 워크스페이스에 합류했습니다.
            </p>
            <Link
              to="/workspaces"
              className="mt-4 inline-block rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
            >
              워크스페이스 목록으로
            </Link>
          </>
        ) : (
          <>
            <p className="mt-3 text-sm text-slate-500">초대를 수락하시겠습니까?</p>
            {mut.isError && (
              <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-600">
                {mut.error instanceof ApiError ? mut.error.message : '수락에 실패했습니다'}
              </p>
            )}
            <div className="mt-4 flex justify-center gap-2">
              <button
                type="button"
                onClick={() => mut.mutate()}
                disabled={mut.isPending}
                className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
              >
                {mut.isPending ? '처리 중...' : '수락'}
              </button>
              <Link to="/workspaces" className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:bg-slate-50">
                취소
              </Link>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
