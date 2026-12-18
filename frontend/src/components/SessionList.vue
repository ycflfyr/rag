<script setup lang="ts">
import { Plus, Trash2 } from '@lucide/vue'
import type { SessionSummary } from '../api/session'
defineProps<{ items: SessionSummary[]; active?: string; busy: boolean }>()
defineEmits<{ create: []; select: [id: string]; remove: [id: string] }>()
</script>
<template>
  <aside aria-label="会话历史" class="history">
    <div class="head"><strong>会话历史</strong><button class="button secondary" :disabled="busy" @click="$emit('create')"><Plus :size="16" />新建会话</button></div>
    <p v-if="!items.length" class="muted">暂无历史会话</p>
    <div class="items">
      <div v-for="item in items" :key="item.id" class="entry" :class="{ selected:item.id === active }">
        <button class="label" :disabled="busy" :aria-current="item.id === active ? 'true' : undefined" @click="$emit('select', item.id)">{{ item.title }}</button>
        <button class="button ghost icon" aria-label="删除会话" title="删除会话" :disabled="busy" @click="$emit('remove', item.id)"><Trash2 :size="15" /></button>
      </div>
    </div>
  </aside>
</template>
<style scoped>
.history { min-width:0; padding:20px 13px; border-right:1px solid #ecebf0; background:#ffffff70; }
.head { display:flex; align-items:center; justify-content:space-between; gap:5px; margin:0 0 14px; }
.head strong { font-size:11px; color:#777a85; letter-spacing:.02em; }
.head :deep(.button) { min-height:32px; padding:5px 8px; font-size:11px; border-radius:8px; }
.entry { display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:center; border-radius:8px; }
.entry.selected { background:var(--accent-soft); color:var(--accent); }
.entry:hover:not(.selected) { background:#f5f4f8; }
.label { text-align:left; background:transparent; border:0; min-width:0; padding:9px 8px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:11px; }
.items { max-height:58vh; overflow-y:auto; }
@media(max-width:740px) { .history { border-right:0; border-bottom:1px solid var(--line); } .items { max-height:115px; } }
</style>
