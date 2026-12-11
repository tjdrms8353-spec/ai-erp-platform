/** fetch 모킹 헬퍼 — 경로+메서드별 응답을 큐/매처로 등록한다. */

export interface MockCall {
  url: string
  method: string
  headers: Record<string, string>
  body: unknown
}

interface Handler {
  match: (url: string, method: string) => boolean
  respond: (url: string, body: unknown) => { status: number; body: unknown } | Promise<{ status: number; body: unknown }>
}

export class MockServer {
  handlers: Handler[] = []
  calls: MockCall[] = []
  private originalFetch: typeof globalThis.fetch = globalThis.fetch

  install() {
    this.originalFetch = globalThis.fetch
    globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      const url = String(input)
      const method = init?.method ?? 'GET'
      const headers = Object.fromEntries(
        Object.entries((init?.headers as Record<string, string>) ?? {}).map(([k, v]) => [k.toLowerCase(), v]),
      )
      let body: unknown = undefined
      if (typeof init?.body === 'string') {
        try { body = JSON.parse(init.body) } catch { body = init.body }
      }
      this.calls.push({ url, method, headers, body })

      // 나중에 등록된(더 구체적인) 핸들러가 우선 — 테스트가 beforeEach 기본값을 덮어쓸 수 있도록 역순 매칭
      for (let i = this.handlers.length - 1; i >= 0; i--) {
        const h = this.handlers[i]
        if (h.match(url, method)) {
          const r = await h.respond(url, body)
          return new Response(JSON.stringify(r.body), {
            status: r.status,
            headers: { 'Content-Type': 'application/json' },
          })
        }
      }
      return new Response(JSON.stringify({ detail: `unhandled: ${method} ${url}` }), { status: 500 })
    }
  }

  restore() {
    globalThis.fetch = this.originalFetch
    this.handlers = []
    this.calls = []
  }

  on(path: string | RegExp, method: string, status: number, responseBody: unknown | ((reqBody: unknown) => unknown)) {
    const match = typeof path === 'string'
      // 문자열 경로는 쿼리스트링 제외 후 "경로 끝 일치" — '/workspaces'가 '/workspaces/1/modules'를 잡아먹지 않도록
      ? (url: string, m: string) => {
          const p = url.split('?')[0]
          return (p === path || p.endsWith(path)) && m === method
        }
      : (url: string, m: string) => path.test(url) && m === method
    this.handlers.push({
      match,
      respond: (_url, reqBody) => ({
        status,
        body: typeof responseBody === 'function' ? (responseBody as (b: unknown) => unknown)(reqBody) : responseBody,
      }),
    })
  }

  count(path: string, method?: string): number {
    return this.calls.filter((c) => c.url.includes(path) && (!method || c.method === method)).length
  }
}
