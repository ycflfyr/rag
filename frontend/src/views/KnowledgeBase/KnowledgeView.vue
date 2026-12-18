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
    <div class="head"><div><p class="eyebrow">企业知识</p><h1 id="library-heading">知识库</h1><p class="subtitle">管理文档并维护可供问答检索的知识内容。</p></div><button class="button secondary" :disabled="!!busy" @click="rebuild"><RefreshCw :size="16" />重建索引</button></div>
    <form class="upload" @submit.prevent="upload">
      <div class="upload-copy"><span class="upload-icon"><Upload :size="18" /></span><div><label for="document-file">导入企业文档</label><p class="muted">支持 TXT、Markdown、PDF、DOCX 格式</p></div></div>
      <input ref="input" id="document-file" aria-label="选择文档" type="file" accept=".txt,.md,.pdf,.docx" :disabled="!!busy" @change="choose">
      <button class="button primary" type="submit" :disabled="!selected || !!busy"><Upload :size="16" />导入文档</button>
      <progress v-if="busy === 'upload'" aria-label="文档上传进度" :value="progress" max="100" />
    </form>
    <p v-if="feedback" class="notice" :class="{ error: failed }" role="status">{{ feedback }}</p>
    <div class="list-head"><div><h2>文档</h2><p class="muted">已添加到知识库的内容</p></div><span class="count" v-if="!loading && !documentError">{{ documents.length }} 份</span></div>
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
.eyebrow { color:var(--accent); font-weight:700; font-size:10px; letter-spacing:.12em; text-transform:uppercase; margin-bottom:5px; }
.subtitle { color:var(--muted); font-size:13px; margin-top:6px; }
.upload { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:12px 18px; align-items:center; margin-top:23px; padding:18px 19px; background:#fff; border:1px solid #ecebf0; border-radius:15px; box-shadow:0 7px 24px #28243d08; }
.upload-copy { display:flex; align-items:center; gap:12px; grid-column:1/-1; }
.upload-icon { width:39px;height:39px; display:grid; place-items:center; flex:none; color:var(--accent); background:var(--accent-soft); border-radius:12px; }
.upload label { font-weight:680; font-size:13px; cursor:pointer; } .upload .muted { font-size:11px; margin-top:2px; }
.upload input { width:100%; min-width:0; padding:5px 0; font-size:12px; } progress { grid-column:1/-1; width:100%; accent-color:var(--accent); }
.list-head { display:flex; justify-content:space-between; align-items:center; margin:29px 0 12px; } h2 { font-size:16px; letter-spacing:-.02em; margin:0; } .list-head .muted { font-size:11px; margin-top:2px; }
.count { border-radius:999px; background:#f1f0f5; color:#686b76; padding:4px 9px; font-size:11px; font-weight:650; }
table { width:100%; border-collapse:separate; border-spacing:0; table-layout:fixed; font-size:12px; text-align:left; overflow:hidden; background:#ffffffad; border:1px solid #ecebf0; border-radius:13px; } th,td { padding:13px 12px; border-bottom:1px solid #efeff3; overflow-wrap:anywhere; } th { color:#888b96; font-size:10px; font-weight:650; background:#faf9fb; } th:first-child { width:46%; } tbody tr:last-child td { border-bottom:0; } tbody tr:hover { background:#fbfaff; } td svg { vertical-align:middle; margin-right:7px; color:var(--accent); }
.document-link { border:0; background:none; color:#343743; cursor:pointer; font:inherit; font-weight:620; text-align:left; } .document-link:hover { color:var(--accent); }
@media(max-width:540px) { .upload { grid-template-columns:1fr; padding:15px; } .upload button { justify-self:start; } th:nth-child(2),td:nth-child(2),th:nth-child(3),td:nth-child(3) { display:none; } th:first-child { width:63%; } th,td { padding:11px 9px; } }
</style>
