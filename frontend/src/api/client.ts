import type { Answer, AuthUser, DocumentDetail, DocumentVersion, Health, IndexSummary, LibraryDocument, RetrievalResult } from '../types/api'

function apiError(status: number, body: unknown) {
  const detail = (body as { detail?: unknown } | null)?.detail
  return new Error(typeof detail === 'string' ? detail : status === 422 ? '请检查输入参数。' : `请求失败（HTTP ${status}）。`)
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  const token = localStorage.getItem('rag_access_token')
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch('/api' + path, { ...init, headers }).catch(() => {
    throw new Error('无法连接服务，请重试。')
  })
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (!response.ok || data === null) throw apiError(response.status, data)
  return data
}

function post<T>(path: string, body?: unknown) {
  return request<T>(path, {
    method: 'POST',
    ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  })
}

export const api = {
  login: (username: string, password: string) => post<{ access_token: string; user: { username: string; role: string } }>('/auth/login', { username, password }),
  me: () => request<AuthUser>('/auth/me'),
  health: () => request<Health>('/health'),
  documents: () => request<{ documents: LibraryDocument[] }>('/documents'),
  document: (id: string) => request<DocumentDetail>('/documents/' + id),
  versions: (id: string) => request<{ versions: DocumentVersion[] }>('/documents/' + id + '/versions'),
  restoreVersion: (id: string, version: number, expected_version: number) =>
    request<DocumentDetail>('/documents/' + id + '/versions/' + version + '/restore', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ expected_version }) }),
  consistency: () => request<{ consistent: boolean; missing_from_disk: string[]; changed_on_disk: string[]; unindexed_documents: string[]; index_documents: number; disk_documents: number; index_chunks: number }>('/knowledge/consistency'),
  saveDocument: (id: string, content: string, expected_version: number) =>
    request<DocumentDetail>('/documents/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content, expected_version }) }),
  deleteDocument: (id: string) => request<IndexSummary>('/documents/' + id, { method: 'DELETE' }),
  uploadVersion: async (id: string, file: File, expected_version: number) => {
    const body = new FormData()
    body.append('file', file)
    body.append('expected_version', String(expected_version))
    return request<DocumentDetail>('/documents/' + id + '/version', { method: 'POST', body })
  },
  ask: (question: string) => post<Answer>('/ask', { question }),
  retrieve: (question: string, top_k: number, min_score: number | null) =>
    post<RetrievalResult>('/retrieval', { question, top_k, min_score }),
  rebuild: () => post<IndexSummary>('/knowledge/rebuild'),
  upload(file: File, progress: (percent: number) => void) {
    return new Promise<{file: string}>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', '/api/documents/import')
      const token = localStorage.getItem('rag_access_token')
      if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)
      xhr.responseType = 'json'
      xhr.timeout = 120_000
      xhr.upload.onprogress = event => {
        if (event.lengthComputable && event.total) progress(100 * event.loaded / event.total)
      }
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300 && xhr.response) resolve(xhr.response)
        else reject(apiError(xhr.status, xhr.response))
      }
      xhr.onerror = () => reject(new Error('上传连接中断，请重试。'))
      xhr.ontimeout = () => reject(new Error('上传超时，请刷新文档列表确认结果。'))
      const body = new FormData()
      body.append('file', file)
      xhr.send(body)
    })
  },
}
