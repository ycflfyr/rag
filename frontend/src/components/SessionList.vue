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
.history { min-width:0; padding:14px; border-right:1px solid var(--line); }
.entry { display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:center; border-radius:8px; }
.entry.selected { background:var(--accent-soft); }
.label { text-align:left; background:transparent; border:0; min-width:0; padding:7px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.items { max-height:48vh; overflow-y:auto; }
@media(max-width:740px) { .history { border-right:0; border-bottom:1px solid var(--line); } .items { max-height:115px; } }
</style>
