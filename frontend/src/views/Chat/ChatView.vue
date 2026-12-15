<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ArrowUp, Layers, Square } from '@lucide/vue'
import SessionList from '../../components/SessionList.vue'
import ConfirmAction from '../../components/ConfirmAction.vue'
import StreamMessage from '../../components/StreamMessage.vue'
import { useChat } from '../../stores/chat'

const chat = useChat()
const input = ref<HTMLTextAreaElement>()
const copyStatus = ref('')
const deleteId = ref<string>()
const examples = ['年假需要提前多久申请？', 'P1 故障需要在多久内响应？', '办公设备申请通常多久反馈？', '产品版本发布前需要完成哪些步骤？']

onMounted(async () => {
  await chat.initialize()
  if (!chat.active && chat.history.length) await chat.open(chat.history[0].id)
})

async function send(question = chat.draft, retry?: string) {
  if (!question.trim() || chat.busy) return
  await chat.send(question, retry)
}

function onEnter(event: KeyboardEvent) {
  if (event.shiftKey || event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  void send()
}

async function copy(answer: string) {
  try { await navigator.clipboard.writeText(answer); copyStatus.value = '已复制回答' }
  catch { copyStatus.value = '无法复制，请手动选择回答。' }
}

async function removeSession() {
  if (deleteId.value) await chat.remove(deleteId.value)
  deleteId.value = undefined
}
</script>

<template>
  <section class="chat-page" aria-label="知识问答">
    <SessionList :items="chat.history" :active="chat.active?.id" :busy="chat.busy" @create="chat.create" @select="chat.open" @remove="deleteId = $event" />
    <div class="chat">
      <div class="conversation">
        <h1 class="page-title">知识问答</h1>
        <p v-if="chat.error && !chat.turns.some(turn => turn.error)" class="notice error" role="alert">{{ chat.error }}</p>
        <div v-if="!chat.turns.length" class="welcome">
          <span class="mark"><Layers :size="23" /></span>
          <div class="examples"><button v-for="example in examples" :key="example" type="button" @click="chat.draft = example; input?.focus()">{{ example }}</button></div>
        </div>
        <template v-else>
          <div class="toolbar"><button class="button secondary" type="button" :disabled="chat.busy" @click="chat.create">新建会话</button></div>
          <div class="turns" role="log" aria-label="问答记录">
            <StreamMessage v-for="turn in chat.turns" :key="turn.id" :turn="turn" :busy="chat.busy" @retry="send(turn.question, turn.id.length === 32 ? turn.id : undefined)" @copy="copy" />
          </div>
        </template>
      </div>
      <div class="composer-area">
        <p v-if="copyStatus" class="muted copy-status" role="status">{{ copyStatus }}</p>
        <form class="composer" @submit.prevent="send()">
          <textarea v-model="chat.draft" ref="input" placeholder="向知识库提问…" aria-label="输入问题" maxlength="2000" rows="2" :disabled="chat.busy" @keydown.enter="onEnter" />
          <button v-if="chat.busy" class="button danger stop" type="button" title="停止生成" aria-label="停止生成" @click="chat.stop"><Square :size="16" fill="currentColor" /></button>
          <button v-else class="button primary icon" type="submit" title="发送问题" aria-label="发送问题" :disabled="!chat.draft.trim()"><ArrowUp :size="19" /></button>
        </form>
        <p class="muted note">回答只使用已检索的知识库证据</p>
      </div>
    </div>
    <ConfirmAction :open="!!deleteId" title="删除会话" description="删除后会移除该会话及其消息，无法恢复。" @cancel="deleteId = undefined" @confirm="removeSession" />
  </section>
</template>

<style scoped>
.chat-page { min-height:calc(100dvh - 58px); display:grid; grid-template-columns:220px minmax(0,1fr); }
.chat { min-width:0; display:flex; flex-direction:column; }
.conversation { width:min(100%,800px); margin:0 auto; padding:20px 24px; flex:1; width:100%; }
.page-title { margin:0 0 18px; font-size:22px; }
.welcome { text-align:center; padding-top:75px; } .mark { margin:auto; display:grid; place-items:center; width:44px; height:44px; color:var(--accent); background:var(--accent-soft); border-radius:8px; }
.welcome h1 { margin:14px 0 26px; font-size:31px; }
.examples { max-width:590px; margin:auto; display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; }
.examples button { min-height:48px; padding:8px; background:white; color:var(--ink); border:1px solid var(--line); border-radius:8px; font-size:13px; }
.examples button:hover { background:var(--rail); }
.toolbar { display:flex; justify-content:flex-end; margin-bottom:10px; }
.composer-area { position:sticky; bottom:0; background:white; padding:8px 24px 13px; }
.composer { display:flex; align-items:end; gap:8px; max-width:752px; margin:auto; border:1px solid #d5dbe5; border-radius:8px; padding:8px; }
.composer:focus-within { border-color:var(--accent); } textarea { border:0; flex:1; min-width:0; padding:5px; resize:vertical; max-height:160px; } textarea:focus { outline:none; }
.note,.copy-status { text-align:center; margin-top:6px; font-size:12px; }
.stop { flex:none; }
@media(max-width:740px) {
  .chat-page { min-height:calc(100dvh - 134px); display:block; }
  .conversation,.composer-area { padding-inline:14px; } .welcome { padding-top:38px; } .welcome h1 { font-size:25px; }
  .examples { grid-template-columns:1fr; }
}
</style>
