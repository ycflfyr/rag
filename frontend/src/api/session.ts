import { request } from './client'
import type { Answer } from '../types/api'

export type TurnState = 'running' | 'completed' | 'failed' | 'interrupted'
export interface Turn { id: string; question: string; state: TurnState; result?: Answer | null; partial?: string; error?: string }
export interface SessionSummary { id: string; title: string; updated: string }
export interface Session extends SessionSummary { turns: Turn[] }
export type StreamEvent =
  | { name: 'start'; data: { id: string; question: string } }
  | { name: 'delta'; data: { text: string } }
  | { name: 'complete'; data: Answer }
  | { name: 'interrupted' | 'error'; data: { message?: string } }

export const sessions = {
  list: () => request<{ sessions: SessionSummary[] }>('/sessions'),
  get: (id: string) => request<Session>('/sessions/' + id),
  create: () => request<Session>('/sessions', { method: 'POST' }),
  remove: (id: string) => request<void>('/sessions/' + id, { method: 'DELETE' }),
  stop: (id: string, turn: string) => request<{interrupted: boolean}>(`/sessions/${id}/turns/${turn}/stop`, { method: 'POST' }),
}

export async function stream(id: string, payload: { question: string } | { retry: string },
  signal: AbortSignal, receive: (event: StreamEvent) => void) {
  const token = localStorage.getItem('rag_access_token')
  const response = await fetch(`/api/sessions/${id}/stream`, {
    method: 'POST', body: JSON.stringify(payload), signal,
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
  }).catch(() => { throw new Error('无法连接服务，请重试。') })
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw new Error(typeof error?.detail === 'string' ? error.detail : '无法开始生成。')
  }
  if (!response.body) throw new Error('浏览器无法读取回答流。')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  let terminal = false
  try {
    while (!terminal) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += value
      let boundary = buffer.indexOf('\n\n')
      while (boundary >= 0) {
        const frame = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        const name = frame.match(/^event: (.+)$/m)?.[1]
        const data = frame.match(/^data: (.+)$/m)?.[1]
        if (name && data) {
          receive({ name, data: JSON.parse(data) } as StreamEvent)
          if (['complete', 'error', 'interrupted'].includes(name)) {
            terminal = true
            break
          }
        }
        boundary = buffer.indexOf('\n\n')
      }
    }
    if (!terminal) throw new Error('连接中断，请重新生成。')
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
