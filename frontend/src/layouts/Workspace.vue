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
      <RouterLink class="brand" to="/chat"><span><Layers :size="20" /></span><strong>知库<small>企业知识工作台</small></strong></RouterLink>
      <p class="nav-label">工作空间</p>
      <nav aria-label="工作台">
        <RouterLink v-for="link in links" :key="link.name" :to="{ name: link.name }">
          <component :is="link.icon" :size="17" aria-hidden="true" />{{ link.label }}
        </RouterLink>
      </nav>
      <div class="health-card"><div class="health"><i :class="{ good: workspace.health }"></i>{{ workspace.health ? '服务正常' : workspace.healthError ? '服务连接异常' : '正在检查服务' }}</div><small>知库工作台 · 本地实例</small></div>
    </aside>
    <main>
      <header><div class="crumb"><span>工作空间</span><span class="slash" aria-hidden="true">/</span><strong>{{ route.meta.title }}</strong></div><span class="environment"><i></i>本地环境</span></header>
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.shell { display:grid; grid-template-columns:244px minmax(0,1fr); min-height:100dvh; }
.rail { height:100dvh; position:sticky; top:0; padding:27px 17px 17px; display:flex; flex-direction:column; background:rgba(255,255,255,.84); border-right:1px solid var(--line); }
.brand { display:flex; align-items:center; gap:11px; margin:0 7px 36px; color:var(--ink); font-size:19px; letter-spacing:-.035em; }
.brand span { width:37px; height:37px; display:grid; place-items:center; background:linear-gradient(145deg,#6f5be7,#4b3abf); color:white; border-radius:12px; box-shadow:0 5px 12px #5142c52b; }
.brand small { display:block; font-size:11px; color:var(--muted); font-weight:500; margin-top:2px; }
.nav-label { margin:0 10px 10px; color:#a0a2ab; font-size:10px; font-weight:700; letter-spacing:.12em; text-transform:uppercase; }
nav { display:grid; gap:5px; }
nav a { display:flex; align-items:center; gap:11px; min-height:43px; padding:7px 11px; border-radius:10px; color:#737783; font-size:13px; font-weight:550; transition:background .16s,color .16s; }
nav a:hover { background:#f6f5fa; color:var(--ink); }
nav a.router-link-active { background:var(--accent-soft); color:var(--accent); font-weight:680; }
.health-card { margin-top:auto; padding:12px 11px 9px; border:1px solid #eeeef2; border-radius:12px; background:#fbfbfc; }
.health { color:var(--ink); display:flex; align-items:center; gap:8px; font-size:12px; font-weight:650; }
.health-card small { display:block; margin:6px 0 0 16px; color:#9a9ca5; font-size:10px; }
.health i { width:7px; height:7px; border-radius:50%; background:#c2767c; box-shadow:0 0 0 3px #f9e9ea; }
.health i.good { background:#38a17a; box-shadow:0 0 0 3px #e6f5ee; }
main { min-width:0; }
.crumb { min-height:58px; display:flex; align-items:center; gap:10px; font-size:12px; color:#9699a3; }
.crumb strong { color:#454955; font-weight:620; }
header { min-height:59px; display:flex; align-items:center; justify-content:space-between; border-bottom:1px solid #ededf0; padding:0 34px; background:#ffffffa8; }
.slash { color:#c6c6ce; }
.environment { color:#858994; font-size:11px; display:flex; align-items:center; gap:7px; }
.environment i { width:6px; height:6px; border-radius:50%; background:#43a77d; }
@media(max-width:740px) {
  .shell { display:block; } .rail { height:auto; position:static; padding:11px 13px 9px; border-right:0; border-bottom:1px solid var(--line); }
  .brand { margin:0 0 9px; font-size:16px; } .brand span { width:31px; height:31px; border-radius:10px; }
  .brand small { display:inline; margin-left:8px; }
  .nav-label,.health-card { display:none; }
  nav { grid-template-columns:repeat(4,minmax(0,1fr)); gap:3px; }
  nav a { justify-content:center; gap:5px; padding:5px 1px; min-height:37px; font-size:11px; }
  nav svg { width:14px; flex:none; } .crumb { min-height:42px; } header { min-height:43px; padding-inline:16px; }
}
@media(max-width:350px) { nav svg { display:none; } }
</style>
