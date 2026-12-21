import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '../api/client'
import type { Answer, AuthUser, Health } from '../types/api'

export const useWorkspace = defineStore('workspace', () => {
  const health = ref<Health>()
  const healthBusy = ref(false)
  const healthError = ref('')
  const consistency = ref<{ consistent: boolean; missing_from_disk: string[]; changed_on_disk: string[]; unindexed_documents: string[]; index_documents: number; disk_documents: number; index_chunks: number }>()
  const consistencyError = ref('')
  const user = ref<AuthUser>()
  const authBusy = ref(false)
  const authError = ref('')
  const authRequired = ref(false)
  async function refreshUser() {
    try {
      user.value = await api.me()
      authRequired.value = user.value.auth_enabled && !localStorage.getItem('rag_access_token')
    } catch (cause) {
      user.value = undefined
      authRequired.value = (cause as Error).message.includes('HTTP 401')
    }
  }
  async function login(username: string, password: string) {
    if (authBusy.value) return
    authBusy.value = true; authError.value = ''
    try {
      const result = await api.login(username, password)
      localStorage.setItem('rag_access_token', result.access_token)
      user.value = { ...result.user, role: result.user.role as AuthUser['role'], auth_enabled: true }
      authRequired.value = false
      window.location.reload()
    } catch (cause) { authError.value = (cause as Error).message }
    finally { authBusy.value = false }
  }
  function logout() {
    localStorage.removeItem('rag_access_token')
    user.value = undefined
    authRequired.value = true
  }
  async function refreshHealth() {
    if (healthBusy.value) return
    healthBusy.value = true
    healthError.value = ''
    try {
      const status = await api.health()
      if (status.status !== 'ok') throw new Error('服务当前未就绪。')
      health.value = status
    } catch (error) {
      health.value = undefined
      healthError.value = (error as Error).message
      if ((error as Error).message.includes('HTTP 401')) authRequired.value = true
    } finally {
      healthBusy.value = false
    }
  }
  async function refreshConsistency() {
    consistencyError.value = ''
    try { consistency.value = await api.consistency() }
    catch (error) { consistency.value = undefined; consistencyError.value = (error as Error).message }
  }
  return { health, healthBusy, healthError, consistency, consistencyError, user, authBusy, authError, authRequired, refreshUser, login, logout, refreshHealth, refreshConsistency }
})

export const useChat = defineStore('chat', () => {
  const turns = ref<{id: number; question: string; answer?: Answer; error?: string}[]>([])
  const pending = ref<number>()
  const draft = ref('')
  let sequence = 0

  async function send(question: string, retry?: number) {
    if (!question.trim() || pending.value !== undefined) return
    const id = retry ?? ++sequence
    if (retry === undefined) {
      turns.value.push({ id, question: question.trim() })
      draft.value = ''
    }
    const turn = turns.value.find(item => item.id === id)
    if (!turn) return
    pending.value = id
    turn.error = undefined
    try {
      turn.answer = await api.ask(turn.question)
    } catch (error) {
      turn.error = (error as Error).message
    } finally {
      pending.value = undefined
    }
  }

  function clear() {
    if (pending.value !== undefined) return
    turns.value = []
    draft.value = ''
  }
  return { turns, draft, pending, send, clear }
})
