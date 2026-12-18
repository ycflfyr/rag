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
        <div class="chat-heading"><div><p class="eyebrow">企业知识助手</p><h1 class="page-title">知识问答</h1></div><span class="mode"><i></i>已连接知识库</span></div>
        <p v-if="chat.error && !chat.turns.some(turn => turn.error)" class="notice error" role="alert">{{ chat.error }}</p>
        <div v-if="!chat.turns.length" class="welcome">
          <span class="mark"><Layers :size="23" /></span>
          <h2>让知识为你所用</h2><p class="welcome-copy">从企业文档中寻找可信答案，每个回答都附有可追溯的来源。</p>
          <p class="suggest-label">试着问问</p>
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
.chat-page { min-height:calc(100dvh - 59px); display:grid; grid-template-columns:248px minmax(0,1fr); }
.chat { min-width:0; display:flex; flex-direction:column; }
.conversation { width:min(100%,900px); margin:0 auto; padding:27px 38px; flex:1; }
.chat-heading { display:flex; justify-content:space-between; align-items:center; margin-bottom:18px; }
.eyebrow { color:var(--accent); font-weight:700; font-size:10px; letter-spacing:.12em; text-transform:uppercase; margin-bottom:4px; }
.page-title { margin:0; font-size:24px; letter-spacing:-.035em; }
.mode { display:flex; align-items:center; gap:7px; color:#777b86; font-size:11px; padding:7px 10px; border:1px solid #ecebf1; background:#ffffffb8; border-radius:999px; }
.mode i { width:6px; height:6px; border-radius:50%; background:#42a77b; }
.welcome { text-align:center; padding:72px 10px 38px; }
.mark { margin:auto; display:grid; place-items:center; width:50px; height:50px; color:var(--accent); background:linear-gradient(145deg,#f1edff,#e9e5ff); border:1px solid #e6e0ff; border-radius:16px; box-shadow:0 7px 20px #5142c512; }
.welcome h2 { margin:17px 0 5px; font-size:25px; letter-spacing:-.04em; }
.welcome-copy { color:var(--muted); font-size:13px; }
.suggest-label { max-width:630px; margin:29px auto 10px; text-align:left; color:#989ba5; font-size:11px; font-weight:650; }
.examples { max-width:630px; margin:auto; display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:9px; }
.examples button { min-height:58px; padding:11px 13px; text-align:left; background:#ffffffc9; color:#454955; border:1px solid #eae9ef; border-radius:12px; font-size:12px; transition:all .16s; }
.examples button:hover { background:white; border-color:#cbc4f4; box-shadow:0 5px 15px #372c720d; transform:translateY(-1px); }
.toolbar { display:flex; justify-content:flex-end; margin-bottom:10px; }
.composer-area { position:sticky; bottom:0; background:linear-gradient(180deg,transparent,#fbfaf9 16%); padding:20px 38px 14px; }
.composer { display:flex; align-items:end; gap:8px; max-width:790px; margin:auto; border:1px solid #e2e0e9; border-radius:15px; padding:9px; background:white; box-shadow:0 8px 26px #28243d0b; transition:border-color .15s,box-shadow .15s; }
.composer:focus-within { border-color:#b8aff7; box-shadow:0 0 0 3px #5b4bd811,0 8px 26px #28243d0b; } textarea { border:0; flex:1; min-width:0; padding:7px 8px; resize:vertical; max-height:160px; background:transparent; } textarea:focus { outline:none; }
.note,.copy-status { text-align:center; margin-top:6px; font-size:12px; }
.stop { flex:none; }
@media(max-width:740px) {
  .chat-page { min-height:calc(100dvh - 134px); display:block; }
  .conversation,.composer-area { padding-inline:17px; } .welcome { padding-top:44px; } .welcome h2 { font-size:22px; }
  .examples { grid-template-columns:1fr; }
}
@media(min-width:741px) and (max-width:980px) {
  .chat-page { grid-template-columns:205px minmax(0,1fr); }
  .conversation,.composer-area { padding-inline:22px; }
  .examples { grid-template-columns:1fr; }
}
@media(max-width:390px) { .mode { font-size:0; padding:8px; } .mode i { width:7px;height:7px } .chat-heading { margin-bottom:12px } }
</style>
