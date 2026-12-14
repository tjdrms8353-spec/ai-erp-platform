/** API 공통 오류 타입 (백엔드 규약: { detail, code }). */
export class ApiError extends Error {
  status: number
  code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

/** 오류 코드 → 한국어 안내. 미등록 코드는 서버 detail을 그대로 사용한다. */
const CODE_MESSAGES: Record<string, string> = {
  AUTH_CONFLICT: '이미 가입된 이메일입니다.',
  INVALID_CREDENTIALS: '이메일 또는 비밀번호가 올바르지 않습니다.',
  TOKEN_EXPIRED: '로그인이 만료되었습니다. 다시 로그인해주세요.',
  UNAUTHORIZED: '로그인이 필요합니다.',
  FORBIDDEN: '이 작업을 수행할 권한이 없습니다.',
  MODULE_DISABLED: '비활성화된 모듈입니다. 워크스페이스 설정에서 모듈을 확인해주세요.',
  NOT_FOUND: '요청한 데이터를 찾을 수 없습니다.',
  DUPLICATE: '이미 사용 중인 값입니다.',
  INVALID_STATE: '현재 상태에서는 수행할 수 없는 작업입니다.',
  VALIDATION_ERROR: '입력값을 확인해주세요.',
  RECEIVABLE_EXCEEDED: '수금액이 미수금을 초과합니다.',
  RECEIPT_EXCEEDED: '입고 수량이 잔여 발주 수량을 초과합니다.',
  INSUFFICIENT_STOCK: '재고가 부족하여 처리할 수 없습니다.',
  IDEMPOTENCY_CONFLICT: '동일 요청 키로 다른 내용이 전송되었습니다.',
  SALE_HAS_PAYMENTS: '수금 내역이 있는 매출은 취소할 수 없습니다.',
  SALE_SHIPPED: '출고된 매출은 취소할 수 없습니다.',
  ALREADY_SHIPPED: '이미 출고된 매출입니다.',
  PURCHASE_HAS_RECEIPTS: '입고 내역이 있는 발주는 취소할 수 없습니다.',
  INACTIVE_ACCOUNT: '비활성화된 계좌에는 거래를 등록할 수 없습니다.',
  INACTIVE_CATEGORY: '비활성화된 분류입니다.',
  CUSTOMER_ROLE_MISMATCH: '거래처의 역할이 이 거래 유형과 맞지 않습니다.',
  CUSTOMER_ROLE_CONFLICT: '기존 거래 이력과 충돌하는 역할 변경입니다.',
  INACTIVE_PRODUCT: '비활성화된 상품은 신규 거래에 등록할 수 없습니다.',
  INVENTORY_NOT_TRACKED: '재고 관리 대상이 아닌 상품입니다.',
  TRACK_INVENTORY_LOCKED: '재고 또는 거래 이력이 있어 재고 관리 여부를 변경할 수 없습니다.',
  CATEGORY_TYPE_MISMATCH: '분류 유형이 거래 유형과 일치하지 않습니다.',
  SYSTEM_CATEGORY: '기본 분류는 변경할 수 없습니다.',
  NETWORK_ERROR: '서버에 연결할 수 없습니다. 네트워크 상태를 확인해주세요.',
  TIMEOUT: '요청 시간이 초과되었습니다. 무료 서버는 첫 요청 시 깨어나는 데 최대 1분이 걸릴 수 있습니다. 잠시 후 다시 시도해주세요.',
  INTERNAL_ERROR: '서버 내부 오류가 발생했습니다. 문제가 반복되면 관리자에게 문의해주세요.',
  LLM_RATE_LIMITED: 'AI 무료 사용량이 일시적으로 초과되었습니다. 잠시 후 다시 시도해주세요.',
  LLM_SERVER_UNAVAILABLE: 'AI 서버에 연결할 수 없습니다. Provider 설정을 확인해주세요.',
  LLM_API_KEY_INVALID: 'AI API 키가 유효하지 않습니다. 관리자에게 문의해주세요.',
}

export function apiErrorMessage(status: number, code: string, detail: string): string {
  if (CODE_MESSAGES[code]) return CODE_MESSAGES[code]
  if (status === 422) return detail || '입력값을 확인해주세요.'
  if (status === 403) return detail || '이 작업을 수행할 권한이 없습니다.'
  if (status === 404) return detail || '요청한 데이터를 찾을 수 없습니다.'
  if (status >= 500) return '서버 오류가 발생했습니다. 잠시 후 다시 시도해주세요.'
  return detail || '요청을 처리하지 못했습니다.'
}

/** unknown 오류 → 사용자 안내 메시지. ApiError면 서버 코드 기반 한국어 메시지를 사용한다. */
export function toUserMessage(e: unknown): string {
  if (e instanceof ApiError) return apiErrorMessage(e.status, e.code, e.message)
  if (e instanceof Error) return e.message
  return '요청을 처리하지 못했습니다.'
}
