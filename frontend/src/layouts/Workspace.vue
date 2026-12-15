<script setup lang="ts">
import { onMounted } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import { Layers, MessagesSquare, FolderOpen, Search, Activity } from '@lucide/vue'
import { useWorkspace } from '../stores/workspace'
const route = useRoute()
const workspace = useWorkspace()
const links = [
  { name: 'chat', label: '知识问答', icon: MessagesSquare },
  { name: 'library', label: '知识库', icon: FolderOpen },
  { name: 'retrieval', label: '检索测试', icon: Search },
  { name: 'system', label: '运行状态', icon: Activity },
]
onMounted(workspace.refreshHealth)
</script>

<template>
  <div class="shell">
    <aside class="rail">
      <RouterLink class="brand" to="/chat"><span><Layers :size="21" /></span><strong>知库<small>企业知识工作台</small></strong></RouterLink>
      <nav aria-label="工作台">
        <RouterLink v-for="link in links" :key="link.name" :to="{ name: link.name }">
          <component :is="link.icon" :size="17" aria-hidden="true" />{{ link.label }}
        </RouterLink>
      </nav>
      <div class="health"><i :class="{ good: workspace.health }"></i>{{ workspace.health ? '服务正常' : workspace.healthError ? '服务连接异常' : '正在检查服务' }}</div>
    </aside>
    <main>
      <header><span>工作台</span><span aria-hidden="true">/</span><strong>{{ route.meta.title }}</strong></header>
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.shell { display:grid; grid-template-columns:220px minmax(0,1fr); min-height:100dvh; }
.rail { height:100dvh; position:sticky; top:0; padding:24px 14px 14px; display:flex; flex-direction:column; background:var(--rail); border-right:1px solid var(--line); }
.brand { display:flex; align-items:center; gap:10px; margin:0 6px 28px; color:var(--ink); font-size:19px; }
.brand span { width:36px; height:36px; display:grid; place-items:center; background:var(--accent); color:white; border-radius:8px; }
.brand small { display:block; font-size:11px; color:var(--muted); font-weight:500; margin-top:2px; }
nav { display:grid; gap:4px; }
nav a { display:flex; align-items:center; gap:9px; min-height:41px; padding:6px 10px; border-radius:8px; color:var(--muted); font-size:14px; }
nav a:hover { background:#edf0f3; }
nav a.router-link-active { background:var(--accent-soft); color:var(--accent); font-weight:650; }
.health { margin-top:auto; padding:14px 8px 4px; border-top:1px solid var(--line); color:var(--muted); display:flex; align-items:center; gap:8px; font-size:12px; }
.health i { width:8px; height:8px; border-radius:50%; background:#8c6870; }
.health i.good { background:#278164; }
main { min-width:0; }
header { min-height:58px; display:flex; align-items:center; gap:10px; border-bottom:1px solid var(--line); padding:0 27px; font-size:13px; color:var(--muted); }
header strong { color:var(--ink); }
@media(max-width:740px) {
  .shell { display:block; } .rail { height:auto; position:static; padding:10px 12px; border-right:0; border-bottom:1px solid var(--line); }
  .brand { margin:0 0 8px; font-size:16px; } .brand span { width:30px; height:30px; }
  .brand small { display:inline; margin-left:8px; }
  nav { grid-template-columns:repeat(4,minmax(0,1fr)); gap:1px; }
  nav a { justify-content:center; gap:4px; padding:4px 1px; font-size:12px; }
  nav svg { width:14px; flex:none; } .health { display:none; } header { min-height:43px; padding-inline:15px; }
}
@media(max-width:350px) { nav svg { display:none; } }
</style>
