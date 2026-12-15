<script setup lang="ts">
import { onMounted } from 'vue'
import { RefreshCw } from '@lucide/vue'
import { useWorkspace } from '../../stores/workspace'
import { modelError } from '../../utils/model'
const workspace = useWorkspace()
const states: Record<string,string> = { not_configured:'未配置 · 使用原文摘录', disabled:'已停用 · 使用原文摘录', unverified:'已配置 · 等待首次调用', available:'最近调用成功', degraded:'最近调用失败' }
onMounted(workspace.refreshHealth)
</script>
<template>
  <section class="page">
    <div class="head"><h1>运行状态</h1><button class="button secondary" :disabled="workspace.healthBusy" @click="workspace.refreshHealth"><RefreshCw :size="16" />刷新状态</button></div>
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
  </section>
</template>
<style scoped>
.stats { margin:16px 0 24px; display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); border-block:1px solid var(--line); }
.stats div { padding:12px 8px; } .stats div + div { border-left:1px solid var(--line); } dt { color:var(--muted); font-size:12px; } dd { margin:3px 0 0; overflow-wrap:anywhere; } .stats dd { font-size:20px; font-weight:650; }
h2 { font-size:16px; } .provider div { padding:9px 0; display:grid; grid-template-columns:110px minmax(0,1fr); border-bottom:1px solid var(--line); }
</style>
