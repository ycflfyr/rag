<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { FileText, RefreshCw, Upload } from '@lucide/vue'
import { api } from '../../api/client'
import { useWorkspace } from '../../stores/workspace'
import type { LibraryDocument } from '../../types/api'
import { useRouter } from 'vue-router'
const router = useRouter()
const workspace = useWorkspace()
const documents = ref<LibraryDocument[]>([])
const documentError = ref('')
const loading = ref(false)
const busy = ref<'upload'|'rebuild'>()
const selected = ref<File>()
const input = ref<HTMLInputElement>()
const progress = ref<number>()
const feedback = ref('')
const failed = ref(false)
async function load() {
  loading.value = true
  documentError.value = ''
  try { documents.value = (await api.documents()).documents }
  catch (error) { documentError.value = (error as Error).message }
  finally { loading.value = false }
}
async function upload() {
  if (!selected.value || busy.value) return
  busy.value = 'upload'
  progress.value = undefined
  failed.value = false
  feedback.value = '正在上传…'
  try {
    const result = await api.upload(selected.value, value => { progress.value = value })
    feedback.value = result.file + ' 已导入，等待重建索引。'
    selected.value = undefined
    if (input.value) input.value.value = ''
    await load()
  } catch (error) { feedback.value = (error as Error).message; failed.value = true }
  finally { busy.value = undefined }
}
async function rebuild() {
  if (busy.value) return
  busy.value = 'rebuild'
  failed.value = false
  feedback.value = '正在重建索引…'
  try {
    const result = await api.rebuild()
    feedback.value = `索引已更新，共 ${result.documents} 份文档、${result.chunks} 个片段。`
    await load()
    await workspace.refreshHealth()
  } catch (error) { feedback.value = (error as Error).message; failed.value = true }
  finally { busy.value = undefined }
}
function choose(event: Event) { selected.value = (event.target as HTMLInputElement).files?.[0] }
function size(bytes: number) { return bytes < 1024 ? bytes + ' B' : (bytes / 1024).toFixed(1) + ' KB' }
onMounted(load)
</script>
<template>
  <section class="page" aria-labelledby="library-heading">
    <div class="head"><h1 id="library-heading">知识库</h1><button class="button secondary" :disabled="!!busy" @click="rebuild"><RefreshCw :size="16" />重建索引</button></div>
    <form class="upload" @submit.prevent="upload">
      <label for="document-file">选择文档 <span class="muted">TXT、Markdown、PDF、DOCX</span></label>
      <input ref="input" id="document-file" type="file" accept=".txt,.md,.pdf,.docx" :disabled="!!busy" @change="choose">
      <button class="button primary" type="submit" :disabled="!selected || !!busy"><Upload :size="16" />导入文档</button>
      <progress v-if="busy === 'upload'" aria-label="文档上传进度" :value="progress" max="100" />
    </form>
    <p v-if="feedback" class="notice" :class="{ error: failed }" role="status">{{ feedback }}</p>
    <div class="list-head"><h2>文档列表</h2><span class="muted" v-if="!loading && !documentError">{{ documents.length }} 份</span></div>
    <p v-if="loading" class="muted" role="status">正在加载文档…</p>
    <div v-else-if="documentError" class="notice error"><p>{{ documentError }}</p><button class="button secondary" @click="load">重新加载文档</button></div>
    <p v-else-if="!documents.length" class="muted">暂无文档</p>
    <table v-else>
      <thead><tr><th scope="col">文档名称</th><th scope="col">格式</th><th scope="col">大小</th><th scope="col">状态</th><th scope="col">操作</th></tr></thead>
      <tbody><tr v-for="file in documents" :key="file.id"><td><FileText :size="15" aria-hidden="true" /><button class="document-link" @click="router.push('/library/' + file.id)">{{ file.name }}</button></td><td>{{ file.type.toUpperCase() }}</td><td>{{ size(file.size) }}</td><td>{{ file.index_status }}</td><td><button class="button ghost" @click="router.push('/library/' + file.id)">查看</button></td></tr></tbody>
    </table>
  </section>
</template>
<style scoped>
.upload { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:8px 12px; align-items:end; padding:13px; background:var(--rail); border-radius:8px; }
.upload label { grid-column:1/-1; font-weight:650; } .upload label span { margin-left:6px; font-weight:400; }
.upload input { width:100%; min-width:0; padding:6px 0; font-size:12px; } progress { grid-column:1/-1; width:100%; accent-color:var(--accent); }
.list-head { display:flex; justify-content:space-between; align-items:center; margin:20px 0 8px; } h2 { font-size:16px; margin:0; }
table { width:100%; border-collapse:collapse; table-layout:fixed; font-size:13px; text-align:left; } th,td { padding:9px 7px; border-bottom:1px solid var(--line); overflow-wrap:anywhere; } th { color:var(--muted); background:var(--rail); } th:first-child { width:46%; } td svg { vertical-align:middle; margin-right:5px; color:var(--accent); }
.document-link { border:0; background:none; color:var(--accent); cursor:pointer; font:inherit; text-align:left; text-decoration:underline; }
@media(max-width:440px) { .upload { grid-template-columns:1fr; } .upload button { justify-self:start; } th:nth-child(2),td:nth-child(2),th:nth-child(3),td:nth-child(3) { display:none; } th:first-child { width:55%; } }
</style>
