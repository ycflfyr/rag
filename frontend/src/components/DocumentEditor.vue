<script setup lang="ts">
import { ref, watch } from 'vue'
const props = defineProps<{ content: string; busy: boolean }>()
const emit = defineEmits<{ save: [content: string]; cancel: []; dirty: [value: boolean] }>()
const draft = ref(props.content)
watch(() => props.content, value => { draft.value = value })
watch(draft, value => emit('dirty', value !== props.content))
</script>
<template>
  <div class="editor">
    <label for="document-content">文档内容</label>
    <textarea id="document-content" v-model="draft" spellcheck="false" :disabled="busy" />
    <div class="actions">
      <button class="button secondary" type="button" :disabled="busy" @click="emit('cancel')">取消修改</button>
      <button class="button primary" type="button" :disabled="busy || draft === content" @click="emit('save', draft)">保存并重新索引</button>
    </div>
  </div>
</template>
<style scoped>
.editor { display:grid; gap:10px; }
textarea { width:100%; min-height:55vh; padding:16px; resize:vertical; font:13px/1.65 Consolas, 'Cascadia Code', monospace; border:1px solid var(--line); border-radius:8px; }
.actions { display:flex; gap:8px; justify-content:flex-end; }
</style>
