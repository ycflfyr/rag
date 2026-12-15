import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { sessions, stream, type Session, type SessionSummary } from '../api/session'

export const useChat = defineStore('chat', () => {
  const history = ref<SessionSummary[]>([])
  const active = ref<Session>()
  const turns = computed(() => active.value?.turns ?? [])
  const draft = ref('')
  const error = ref('')
  const busy = ref(false)
  const stopping = ref(false)
  let controller: AbortController | undefined
  let serverTurn: string | undefined
  let ready = false
  function message(cause: unknown) {
    const text = cause instanceof Error ? cause.message : String(cause)
    return text === 'Failed to fetch' ? '无法连接服务，请重试。' : text
  }

  async function refresh() {
    history.value = (await sessions.list()).sessions
  }
  async function initialize() {
    if (ready || busy.value) return
    busy.value = true
    try { await refresh(); ready = true }
    catch (cause) { error.value = message(cause) }
    finally { busy.value = false }
  }
  async function change(operation: () => Promise<void>) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try { await operation() }
    catch (cause) { error.value = message(cause) }
    finally { busy.value = false }
  }
  async function open(id: string) {
    await change(async () => { active.value = await sessions.get(id); draft.value = '' })
  }
  async function create() {
    await change(async () => { active.value = await sessions.create(); draft.value = ''; await refresh() })
  }
  async function remove(id: string) {
    await change(async () => {
      await sessions.remove(id)
      if (active.value?.id === id) { active.value = undefined; draft.value = '' }
      await refresh()
    })
  }
  async function send(question: string, retry?: string) {
    const text = question.trim()
    if (!text) return
    await change(async () => {
      if (!active.value) active.value = await sessions.create()
      const session = active.value
      const index = retry ? session.turns.findIndex(turn => turn.id === retry) : session.turns.length
      if (index < 0) return
      const old = session.turns[index]
      session.turns[index] = { id: retry ?? 'pending', question: text, state: 'running', partial: '' }
      const turn = session.turns[index]
      if (!retry) draft.value = ''
      controller = new AbortController()
      serverTurn = undefined
      try {
        await stream(session.id, retry ? { retry } : { question: text }, controller.signal, event => {
          if (event.name === 'start') { serverTurn = event.data.id; turn.id = event.data.id }
          if (event.name === 'delta') turn.partial += event.data.text
          if (event.name === 'complete') { turn.state = 'completed'; turn.result = event.data }
          if (event.name === 'interrupted') turn.state = 'interrupted'
          if (event.name === 'error') { turn.state = 'failed'; turn.error = event.data.message }
        })
      } catch (cause) {
        turn.state = 'interrupted'
        turn.error = controller.signal.aborted ? undefined : message(cause)
        if (!serverTurn && !controller.signal.aborted) {
          turn.state = 'failed'
          turn.error = message(cause)
          throw cause
        }
        if (serverTurn) await sessions.stop(session.id, serverTurn).catch(() => {})
      } finally {
        controller = undefined
        serverTurn = undefined
        stopping.value = false
        await refresh().catch(() => {})
      }
    })
  }
  async function stop() {
    if (!controller || stopping.value || !active.value) return
    const current = controller
    stopping.value = true
    try {
      if (!serverTurn) current.abort()
      else await sessions.stop(active.value.id, serverTurn)
    } catch {
      current.abort()
      error.value = '连接中断，请重新打开会话核对状态。'
    } finally { stopping.value = false }
  }
  return { history, active, turns, draft, error, busy, stopping, initialize, open, create, remove, send, stop,
    clear: () => { active.value = undefined; draft.value = '' } }
})
