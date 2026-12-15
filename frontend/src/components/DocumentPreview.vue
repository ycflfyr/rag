<script setup lang="ts">
import { computed } from 'vue'
import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'
import type { DocumentDetail } from '../types/api'
const props = defineProps<{ document: DocumentDetail }>()
const markdown = new MarkdownIt({ html: false, linkify: false })
markdown.validateLink = (url: string) => /^(https?:|mailto:|\/|#)/i.test(url)
const safeHtml = computed(() => DOMPurify.sanitize(markdown.render(props.document.content)))
</script>
<template>
  <div v-if="document.type === 'pdf'"><p v-if="document.parse_status === 'failed'" class="notice error" role="alert">{{ document.parse_error || 'PDF 无法提取文本，仍可预览原件。' }}</p><iframe class="pdf" :src="`/api/documents/${document.id}/preview`" title="PDF 页面预览" /><p><a :href="`/api/documents/${document.id}/preview`" target="_blank" rel="noopener">查看 PDF 原件</a></p></div>
  <div v-else-if="document.parse_status === 'failed'" class="notice error" role="alert">{{ document.parse_error || '文档无法解析' }}</div>
  <article v-else-if="document.type === 'md'" class="markdown" v-html="safeHtml" />
  <pre v-else-if="['txt','docx'].includes(document.type)" class="text-preview">{{ document.content }}</pre>
  <p v-else class="notice error">暂不支持该格式预览。</p>
</template>
<style scoped>
.pdf { width:100%; min-height:68vh; border:1px solid var(--line); }
.text-preview { white-space:pre-wrap; overflow-wrap:anywhere; font:inherit; line-height:1.7; }
.markdown { line-height:1.7; overflow-wrap:anywhere; }
.markdown h1,.markdown h2,.markdown h3 { margin:18px 0 8px; }
.markdown p { margin:7px 0; }
</style>
