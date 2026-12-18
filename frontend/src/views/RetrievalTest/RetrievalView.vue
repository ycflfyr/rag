<script setup lang="ts">
import { ref } from 'vue'
import { Search } from '@lucide/vue'
import EvidenceList from '../../components/EvidenceList.vue'
import { api } from '../../api/client'
import type { RetrievalResult } from '../../types/api'
const question = ref('')
const topK = ref(5)
const minimum = ref<number | ''>('')
const result = ref<RetrievalResult>()
const previous = ref<RetrievalResult>()
const busy = ref(false)
const error = ref('')
const currentLabel = ref('')
const previousLabel = ref('')
async function run() {
  if (!question.value.trim() || busy.value) return
  const submitted = question.value.trim()
  const requestedTopK = topK.value
  const requestedMinimum = minimum.value
  busy.value = true
  error.value = ''
  try {
    const next = await api.retrieve(submitted, requestedTopK, requestedMinimum === '' ? null : requestedMinimum)
    previous.value = result.value
    previousLabel.value = currentLabel.value
    result.value = next
    currentLabel.value = `${submitted} · Top-K ${requestedTopK} · 最低分 ${next.min_score}`
  } catch (cause) { error.value = (cause as Error).message }
  finally { busy.value = false }
}
</script>
<template>
  <section class="page">
    <h1>检索测试</h1>
    <form class="query" @submit.prevent="run">
      <label>查询内容<input v-model="question" class="field" required maxlength="2000"></label>
      <label>Top-K<input v-model.number="topK" class="field" type="number" min="1" max="10" required></label>
      <label>最低分<input v-model.number="minimum" class="field" type="number" min="0" max="10" step="any" placeholder="默认"></label>
      <button class="button primary" :disabled="busy"><Search :size="16" />运行测试</button>
    </form>
    <p v-if="busy" class="notice" role="status">正在检索…</p>
    <p v-if="error" class="notice error" role="alert">{{ error }}</p>
    <div class="comparison" :class="{ paired: previous }">
      <section v-if="result">
        <h2>本次结果</h2><p class="muted">{{ currentLabel }}</p>
        <p class="muted">{{ result.strategy }} · {{ result.sources.filter(item => item.accepted).length }} / {{ result.sources.length }} 达标 · {{ result.elapsed_ms }} ms</p>
        <EvidenceList :entries="result.sources" ranked />
        <p v-if="!result.sources.length" class="notice">没有召回片段。</p>
      </section>
      <section v-if="previous"><h2>上次结果</h2><p class="muted">{{ previousLabel }}</p><EvidenceList :entries="previous.sources" ranked /><p v-if="!previous.sources.length" class="notice">没有召回片段。</p></section>
    </div>
    <p v-if="!busy && !result && !error" class="muted empty">暂无测试结果</p>
  </section>
</template>
<style scoped>
.query { display:grid; grid-template-columns:minmax(0,1fr) 76px 88px auto; gap:11px; align-items:end; margin:22px 0 18px; padding:17px; background:#fff; border:1px solid #ecebf0; border-radius:14px; box-shadow:0 7px 24px #28243d08; }
.query label { color:#717580; font-size:11px; font-weight:620; }
.query input { display:block; margin-top:4px; }
.comparison { display:grid; gap:18px; } .comparison.paired { grid-template-columns:repeat(2,minmax(0,1fr)); }
.comparison > section { min-width:0; padding:17px; background:#ffffffb8; border:1px solid #ecebf0; border-radius:14px; }
h2 { font-size:15px; letter-spacing:-.02em; margin:0 0 5px; } .muted { overflow-wrap:anywhere; } .empty { margin-top:14px; }
@media(max-width:670px) { .query { grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto; } .query label:first-child { grid-column:1/-1; } .comparison.paired { grid-template-columns:minmax(0,1fr); } }
</style>
