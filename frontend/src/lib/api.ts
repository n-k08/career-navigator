let token: string | null = null
let refreshPromise: Promise<boolean> | null = null
export function setToken(value: string | null) { token = value }
export async function restoreSession(): Promise<boolean> {
  if (!refreshPromise) refreshPromise = fetch('/api/auth/refresh', { method: 'POST', credentials: 'include' }).then(async r => { if (!r.ok) return false; setToken((await r.json()).access_token); return true }).catch(() => false).finally(() => { refreshPromise = null })
  return refreshPromise
}
export class ApiError extends Error { constructor(message: string, public status: number) { super(message) } }
export async function api<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers)
  if (!(init.body instanceof FormData) && init.body) headers.set('Content-Type', 'application/json')
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch('/api' + path, { ...init, headers, credentials: 'include' })
  if (response.status === 401 && retry && !path.startsWith('/auth/')) {
    if (await restoreSession()) return api(path, init, false)
    window.dispatchEvent(new Event('session-expired'))
  }
  if (!response.ok) { const data = await response.json().catch(() => null); throw new ApiError(data?.error?.message || 'The service is unavailable. Please try again.', response.status) }
  return response.json()
}
export const post = <T>(path: string, body?: unknown) => api<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })
export const put = <T>(path: string, body: unknown) => api<T>(path, { method: 'PUT', body: JSON.stringify(body) })
export function downloadText(filename: string, content: string) { const url = URL.createObjectURL(new Blob([content], { type: 'text/plain;charset=utf-8' })); const link = document.createElement('a'); link.href = url; link.download = filename; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000) }
export async function downloadResume(id: string, filename: string) {
  const response = await fetch(`/api/resumes/${id}/file`, { headers: { Authorization: `Bearer ${token}` } })
  if (!response.ok) throw new Error('Could not download the original resume')
  const url = URL.createObjectURL(await response.blob()); const a = document.createElement('a'); a.href = url; a.download = filename; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
}
export function safeHref(url: string) { return /^https?:\/\//i.test(url) ? url : undefined }
export function formatDate(value: string) { return new Date(value).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) }
export function splitList(value: string) { return value.split(',').map(s => s.trim()).filter(Boolean) }
export const statuses = ['Saved', 'Preparing', 'Applied', 'Assessment', 'Interview', 'Offer', 'Rejected', 'Withdrawn']
