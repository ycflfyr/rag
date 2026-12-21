<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { api } from '../../api/client'
import type { DocumentDetail as Detail, DocumentVersion } from '../../types/api'
import DocumentEditor from '../../components/DocumentEditor.vue'
import DocumentPreview from '../../components/DocumentPreview.vue'
import DocumentVersionHistory from '../../components/DocumentVersionHistory.vue'
import ConfirmAction from '../../components/ConfirmAction.vue'
const route = useRoute()
const router = useRouter()
const id = computed(() => String(route.params.id))
const document = ref<Detail>()
const versions = ref<DocumentVersion[]>([])
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const feedback = ref('')
const editing = ref(false)
const dirty = ref(false)
const deleting = ref(false)
const fileInput = ref<HTMLInputElement>()
async function load() {
  loading.value = true; error.value = ''
  try {
    document.value = await api.document(id.value)
    versions.value = (await api.versions(id.value)).versions
  } catch (cause) { error.value = (cause as Error).message }
  finally { loading.value = false }
}
async function save(content: string) {
  if (!document.value || busy.value) return
  busy.value = true; error.value = ''; feedback.value = ''
  try {
    document.value = await api.saveDocument(id.value, content, document.value.version)
    versions.value = (await api.versions(id.value)).versions
    editing.value = false; dirty.value = false; feedback.value = '保存成功，索引已更新。'
  } catch (cause) { error.value = (cause as Error).message }
  finally { busy.value = false }
}
async function uploadVersion(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file || !document.value || busy.value) return
  busy.value = true; error.value = ''; feedback.value = ''
  try {
    document.value = await api.uploadVersion(id.value, file, document.value.version)
    versions.value = (await api.versions(id.value)).versions
    feedback.value = '新版本上传成功，索引已更新。'
  } catch (cause) { error.value = (cause as Error).message }
  finally { busy.value = false; if (fileInput.value) fileInput.value.value = '' }
}
async function reindex() {
  if (!document.value || busy.value) return
  busy.value = true; error.value = ''; feedback.value = ''
  try { await api.rebuild(); await load(); feedback.value = '索引已更新。' }
  catch (cause) { error.value = (cause as Error).message }
  finally { busy.value = false }
}
async function restore(version: number) {
  if (!document.value || busy.value || version === document.value.version) return
  if (!window.confirm(`确认恢复到 v${version}？当前内容会保存为新版本。`)) return
  busy.value = true; error.value = ''; feedback.value = ''
  try {
    document.value = await api.restoreVersion(id.value, version, document.value.version)
    versions.value = (await api.versions(id.value)).versions
    feedback.value = `已恢复 v${version}，并生成新版本 v${document.value.version}。`
  } catch (cause) { error.value = (cause as Error).message }
  finally { busy.value = false }
}
async function remove() {
  if (!document.value || busy.value) return
  busy.value = true; error.value = ''
  try { await api.deleteDocument(id.value); await router.replace('/library') }
  catch (cause) { error.value = (cause as Error).message }
  finally { busy.value = false; deleting.value = false }
}
function openEditor() { error.value = ''; feedback.value = ''; editing.value = true }
function cancelEdit() { editing.value = false; dirty.value = false }
function beforeUnload(event: BeforeUnloadEvent) { if (dirty.value) { event.preventDefault(); event.returnValue = '' } }
onBeforeRouteLeave(() => !dirty.value || window.confirm('有未保存的修改，确定离开吗？'))
onMounted(() => { window.addEventListener('beforeunload', beforeUnload); void load() })
onUnmounted(() => window.removeEventListener('beforeunload', beforeUnload))
</script>
<template>
  <section class="page detail">
    <div class="head"><h1>文档详情</h1><button class="button secondary" @click="router.push('/library')">返回知识库</button></div>
    <p v-if="loading" role="status">正在读取文档…</p>
    <p v-if="busy" class="notice" role="status">正在处理文档并更新索引…</p>
    <p v-if="error" class="notice error" role="alert">{{ error }}</p>
    <p v-if="feedback" class="notice" role="status">{{ feedback }}</p>
    <template v-if="document">
      <h2>{{ document.name }}</h2>
      <dl class="facts">
        <div><dt>格式</dt><dd>{{ document.type.toUpperCase() }}</dd></div>
        <div><dt>大小</dt><dd>{{ document.size }} B</dd></div>
        <div><dt>切片</dt><dd>{{ document.chunk_count }}</dd></div>
        <div><dt>版本</dt><dd>v{{ document.version }}</dd></div>
        <div><dt>索引状态</dt><dd>{{ document.index_status }}</dd></div>
        <div><dt>最后更新时间</dt><dd>{{ new Date(document.updated_at).toLocaleString() }}</dd></div>
      </dl>
      <div class="actions">
        <button v-if="['md','txt'].includes(document.type) && !editing" class="button secondary" :disabled="busy" @click="openEditor">编辑</button>
        <button class="button secondary" :disabled="busy || editing" @click="reindex">重新索引</button>
        <label class="button secondary" for="new-version" :aria-disabled="busy || editing">上传新版本</label>
        <input id="new-version" ref="fileInput" type="file" :accept="'.' + document.type" :disabled="busy || editing" @change="uploadVersion" />
        <button class="button secondary" :disabled="busy || editing" @click="deleting = true">删除</button>
      </div>
      <DocumentEditor v-if="editing" :content="document.content" :busy="busy" @save="save" @cancel="cancelEdit" @dirty="dirty = $event" />
      <DocumentPreview v-else :document="document" />
      <DocumentVersionHistory :versions="versions" :busy="busy" @restore="restore" />
      <section class="chunks"><h2>文档切片（{{ document.chunks.length }}）</h2>
        <details v-for="(chunk, index) in document.chunks" :key="chunk.chunk_uid"><summary>片段 {{ index + 1 }}</summary><pre>{{ chunk.text }}</pre></details>
      </section>
    </template>
    <ConfirmAction :open="deleting" title="删除文档" description="删除文档后会同步更新索引，且无法撤销。" @cancel="deleting = false" @confirm="remove" />
  </section>
</template>
<style scoped>
.detail { max-width:1000px; } .detail > h2 { font-size:21px; letter-spacing:-.035em; margin:22px 0 14px; }
.facts { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; margin:0; }
.facts > div { padding:13px 14px; background:#fff; border:1px solid #ecebf0; border-radius:12px; box-shadow:0 5px 16px #28243d07; }
dt { font-size:10px; color:var(--muted); text-transform:uppercase; letter-spacing:.04em; } dd { margin:4px 0 0; overflow-wrap:anywhere; font-size:13px; font-weight:620; }
.actions { display:flex; gap:8px; flex-wrap:wrap; margin:18px 0; padding:12px 0; border-block:1px solid #efeff3; }
#new-version { position:absolute; width:1px; height:1px; opacity:0; }
.actions label[aria-disabled="true"] { opacity:.55; pointer-events:none; }
.chunks { margin-top:25px; padding:17px; background:#fff; border:1px solid #ecebf0; border-radius:13px; } .chunks h2 { font-size:14px; margin:0 0 8px; } details { border-bottom:1px solid #f0eff3; padding:10px 0; } details:last-child { border-bottom:0; }
summary { cursor:pointer; color:#5d616d; font-size:12px; } pre { white-space:pre-wrap; overflow-wrap:anywhere; font:inherit; margin:9px 0 0; padding:11px 12px; background:#faf9fb; border-radius:9px; color:#4a4d56; font-size:12px; line-height:1.7; }
@media(max-width:600px) { .facts { grid-template-columns:repeat(2,minmax(0,1fr)); } }
</style>
