<script setup lang="ts">
import { onMounted } from 'vue'
import { RefreshCw } from '@lucide/vue'
import { useWorkspace } from '../../stores/workspace'
import { modelError } from '../../utils/model'
const workspace = useWorkspace()
const states: Record<string,string> = { not_configured:'未配置 · 使用原文摘录', disabled:'已停用 · 使用原文摘录', unverified:'已配置 · 等待首次调用', available:'最近调用成功', degraded:'最近调用失败' }
onMounted(() => { void workspace.refreshConsistency() })
</script>
<template>
  <section class="page">
    <div class="head"><h1>运行状态</h1><button class="button secondary" :disabled="workspace.healthBusy" @click="() => { workspace.refreshHealth(); workspace.refreshConsistency() }"><RefreshCw :size="16" />刷新状态</button></div>
    <p v-if="workspace.healthError" class="notice error" role="alert">{{ workspace.healthError }}</p>
    <p v-if="workspace.healthBusy" class="muted" role="status">正在检查服务…</p>
    <dl class="stats">
      <div><dt>API 服务</dt><dd>{{ workspace.health ? '运行正常' : workspace.healthError ? '连接异常' : '—' }}</dd></div>
      <div><dt>已索引文档</dt><dd>{{ workspace.health?.knowledge_base.documents ?? '—' }}</dd></div>
      <div><dt>证据片段</dt><dd>{{ workspace.health?.knowledge_base.chunks ?? '—' }}</dd></div>
    </dl>
    <h2>模型服务</h2>
    <dl class="provider">
      <div><dt>Provider 状态</dt><dd>{{ states[workspace.health?.provider?.state ?? ''] ?? '—' }}</dd></div>
      <div><dt>模型</dt><dd>{{ workspace.health?.provider?.model ?? '—' }}</dd></div>
      <div><dt>最近调用</dt><dd v-if="workspace.health?.provider?.last_call">{{ new Date(workspace.health.provider.last_call.at).toLocaleString() }}<template v-if="workspace.health.provider.last_call.elapsed_ms != null"> · {{ workspace.health.provider.last_call.elapsed_ms }} ms</template><template v-if="workspace.health.provider.last_call.usage?.total_tokens != null"> · {{ workspace.health.provider.last_call.usage.total_tokens }} Token</template></dd><dd v-else>—</dd></div>
      <div><dt>最近错误</dt><dd>{{ workspace.health?.provider?.last_error?.error_type ? modelError(workspace.health.provider.last_error.error_type) + ' · ' + new Date(workspace.health.provider.last_error.at).toLocaleString() : '—' }}</dd></div>
    </dl>
    <h2 class="consistency-title">文档与索引</h2>
    <p v-if="workspace.consistencyError" class="notice error" role="alert">一致性检查失败：{{ workspace.consistencyError }}</p>
    <dl v-else-if="workspace.consistency" class="provider">
      <div><dt>同步状态</dt><dd>{{ workspace.consistency.consistent ? '一致' : '需要处理' }}</dd></div>
      <div><dt>文档 / 索引</dt><dd>{{ workspace.consistency.disk_documents }} / {{ workspace.consistency.index_documents }}</dd></div>
      <div><dt>已索引片段</dt><dd>{{ workspace.consistency.index_chunks }}</dd></div>
      <div v-if="workspace.consistency.changed_on_disk.length"><dt>磁盘内容变更</dt><dd>{{ workspace.consistency.changed_on_disk.join('、') }}</dd></div>
      <div v-if="workspace.consistency.missing_from_disk.length"><dt>磁盘缺失</dt><dd>{{ workspace.consistency.missing_from_disk.join('、') }}</dd></div>
      <div v-if="workspace.consistency.unindexed_documents.length"><dt>尚未索引</dt><dd>{{ workspace.consistency.unindexed_documents.join('、') }}</dd></div>
    </dl>
  </section>
</template>
<style scoped>
.stats { margin:22px 0 31px; display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; }
.stats div { padding:17px 18px; background:#fff; border:1px solid #ecebf0; border-radius:13px; box-shadow:0 6px 20px #28243d07; }
dt { color:var(--muted); font-size:11px; } dd { margin:5px 0 0; overflow-wrap:anywhere; } .stats dd { font-size:24px; line-height:1.2; letter-spacing:-.04em; font-weight:680; }
h2 { font-size:16px; letter-spacing:-.02em; margin:0 0 9px; } .consistency-title { margin-top:28px; } .provider { padding:4px 17px; background:#fff; border:1px solid #ecebf0; border-radius:13px; }
.provider div { padding:12px 0; display:grid; grid-template-columns:140px minmax(0,1fr); border-bottom:1px solid #f0eff3; } .provider div:last-child { border-bottom:0; }
@media(max-width:550px) { .stats { gap:7px; } .stats div { padding:12px 9px; } .stats dd { font-size:20px; } .provider { padding-inline:12px; } .provider div { grid-template-columns:100px minmax(0,1fr); gap:8px; } }
</style>
