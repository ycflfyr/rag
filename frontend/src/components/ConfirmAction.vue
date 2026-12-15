<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
const props = defineProps<{ title: string; description: string; open: boolean }>()
const emit = defineEmits<{ confirm: []; cancel: [] }>()
const dialog = ref<HTMLDialogElement>()
watch(() => props.open, async open => {
  await nextTick()
  if (open && !dialog.value?.open) dialog.value?.showModal()
  else if (!open && dialog.value?.open) dialog.value.close()
}, { immediate: true })
</script>
<template>
  <dialog ref="dialog" aria-labelledby="confirm-title" @cancel.prevent="emit('cancel')">
    <h2 id="confirm-title">{{ title }}</h2><p>{{ description }}</p>
    <div><button class="button secondary" autofocus @click="emit('cancel')">取消</button>
      <button class="button danger" @click="emit('confirm')">确认删除</button></div>
  </dialog>
</template>
<style scoped>
dialog { border:1px solid var(--line); border-radius:8px; width:min(440px, calc(100vw - 32px)); padding:20px; color:var(--ink); }
dialog::backdrop { background:#20252d66; } h2 { font-size:17px; margin:0 0 8px; }
p { overflow-wrap:anywhere; } div { display:flex; justify-content:flex-end; gap:8px; margin-top:16px; }
.danger { background:var(--bad); color:white; }
</style>
