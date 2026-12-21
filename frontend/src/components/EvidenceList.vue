<script setup lang="ts">
import { ChevronDown, FileText } from '@lucide/vue'
import type { Evidence } from '../types/api'
defineProps<{ title?: string; entries: Evidence[]; ranked?: boolean }>()
</script>
<template>
  <section v-if="entries.length" class="evidence">
    <h3 v-if="title">{{ title }}（{{ entries.length }}）</h3>
    <details v-for="(entry,index) in entries" :key="entry.citation_id ?? entry.chunk_uid ?? index">
      <summary>
        <FileText :size="16" aria-hidden="true" />
        <strong>{{ entry.source }}</strong>
        <span v-if="ranked" class="muted rank">#{{ entry.rank ?? index + 1 }} · {{ entry.score }}</span>
        <span v-if="entry.accepted === false" class="muted">低于阈值</span>
        <ChevronDown class="chevron" :size="15" aria-hidden="true"/>
      </summary>
      <div class="excerpt">
        <p class="muted">{{ entry.path || entry.source }}<template v-if="entry.metadata?.page_start"> · 第 {{ entry.metadata.page_start }}<template v-if="entry.metadata.page_end && entry.metadata.page_end !== entry.metadata.page_start">–{{ entry.metadata.page_end }}</template> 页</template><template v-if="entry.metadata?.chunk_index != null"> · 片段 {{ entry.metadata.chunk_index + 1 }}</template></p>
        <p class="verbatim">{{ entry.excerpt }}</p>
      </div>
    </details>
  </section>
</template>
<style scoped>
.evidence { margin-top:18px; } h3 { font-size:11px; color:#777a86; letter-spacing:.04em; text-transform:uppercase; margin:0 0 9px; }
details { border:1px solid #ecebf0; background:#fff; border-radius:12px; margin-bottom:8px; overflow:hidden; transition:border-color .16s,box-shadow .16s; }
details[open] { border-color:#d9d4f5; box-shadow:0 5px 16px #3d32800d; }
summary { display:flex; align-items:center; gap:8px; cursor:pointer; padding:11px 12px; list-style:none; font-size:12px; }
summary::-webkit-details-marker { display:none; }
summary strong { min-width:0; overflow-wrap:anywhere; } summary > svg { flex:none; color:var(--accent); }
summary .muted { font-size:11px; } .rank { white-space:nowrap; } .chevron { margin-left:auto; }
details[open] .chevron { transform:rotate(180deg); } summary:hover { background:#faf9fd; }
.excerpt { padding:12px 13px 14px; border-top:1px solid #f0eff3; background:#fcfbfd; } .excerpt .muted { margin-bottom:7px; overflow-wrap:anywhere; font-size:11px; }
.excerpt .verbatim { color:#424550; font-size:12px; line-height:1.75; }
</style>
