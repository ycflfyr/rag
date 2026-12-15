import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '../api/client'
import type { Answer, Health } from '../types/api'

export const useWorkspace = defineStore('workspace', () => {
  const health = ref<Health>()
  const healthBusy = ref(false)
  const healthError = ref('')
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
    } finally {
      healthBusy.value = false
    }
  }
  return { health, healthBusy, healthError, refreshHealth }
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
