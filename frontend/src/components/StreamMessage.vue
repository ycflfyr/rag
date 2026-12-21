<script setup lang="ts">
import { Copy, RotateCcw } from '@lucide/vue'
import EvidenceList from './EvidenceList.vue'
import RequestState from './RequestState.vue'
import type { Turn } from '../api/session'
import { answerMode } from '../utils/model'
import type { Answer } from '../types/api'
defineProps<{ turn: Turn; busy: boolean }>()
defineEmits<{ retry: []; copy: [value: string] }>()
function related(answer: Answer) {
  const cited = new Set(answer.citations.map(item => item.citation_id))
  return answer.sources.filter(item => !cited.has(item.chunk_uid))
}
</script>
<template>
  <article class="turn">
    <p class="question verbatim">{{ turn.question }}</p>
    <div>
      <h2>知识助手 <small v-if="turn.result">{{ answerMode(turn.result) }}</small></h2>
      <RequestState :busy="turn.state === 'running' && !turn.partial" :error="turn.error" waiting="正在检索并准备回答…" />
      <p v-if="turn.state === 'interrupted'" class="muted" role="status">生成已中断</p>
      <p v-if="turn.state === 'failed' && !turn.error" class="muted">生成失败</p>
      <p v-if="turn.result || turn.partial" class="verbatim answer">{{ turn.result?.answer || turn.partial }}</p>
      <button v-if="turn.result" class="button ghost icon" title="复制回答" aria-label="复制回答" @click="$emit('copy', turn.result.answer)"><Copy :size="16" /></button>
      <button v-if="turn.state !== 'running'" class="button ghost" :disabled="busy" @click="$emit('retry')"><RotateCcw :size="15" />{{ turn.result ? '重新生成' : '重试' }}</button>
      <template v-if="turn.result">
        <EvidenceList title="引用来源" :entries="turn.result.citations" />
        <EvidenceList title="其他召回片段" :entries="related(turn.result)" ranked />
      </template>
    </div>
  </article>
</template>
<style scoped>
.turn { display:grid; gap:12px; margin:16px 0 30px; }
.question { justify-self:end; max-width:82%; background:var(--accent); color:#fff; padding:10px 14px; border-radius:15px 15px 4px 15px; box-shadow:0 4px 12px #5142c520; font-size:13px; }
.turn > div { max-width:92%; padding:14px 16px 15px; background:#fff; border:1px solid #ecebf0; border-radius:4px 15px 15px 15px; box-shadow:0 5px 18px #28243d08; }
h2 { margin:0 0 8px; font-size:13px; } small { color:var(--muted); font-weight:500; margin-left:5px; }
.answer { line-height:1.85; color:#363943; font-size:13px; }
.turn .button { margin-top:9px; }
@media(max-width:740px) { .question,.turn > div { max-width:94%; } }
</style>
