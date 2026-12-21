<script setup lang="ts">
import type { DocumentVersion } from '../types/api'
defineProps<{ versions: DocumentVersion[]; busy?: boolean }>()
defineEmits<{ restore: [version: number] }>()
</script>
<template>
  <section aria-label="版本历史"><h2>版本历史</h2>
    <p v-if="!versions.length" class="muted">暂无版本记录</p>
    <ul v-else><li v-for="item in versions" :key="item.version">
      <strong>v{{ item.version }}</strong><span v-if="item.current">当前</span><button v-else class="button ghost" :disabled="busy" @click="$emit('restore', item.version)">恢复此版本</button>
      <time :datetime="item.updated_at">{{ new Date(item.updated_at).toLocaleString() }}</time>
      <code>{{ item.content_hash.slice(0, 12) }}</code>
    </li></ul>
  </section>
</template>
<style scoped>
ul { padding:0; list-style:none; } li { display:flex; align-items:center; flex-wrap:wrap; gap:10px; padding:9px 0; border-bottom:1px solid var(--line); font-size:12px; }
time,code { color:var(--muted); } h2 { font-size:16px; }
.button { margin-left:auto; min-height:30px; padding:4px 8px; font-size:11px; }
</style>
