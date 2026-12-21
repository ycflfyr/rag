<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import { Layers, MessagesSquare, FolderOpen, Search, Activity } from '@lucide/vue'
import { useWorkspace } from '../stores/workspace'
const route = useRoute()
const workspace = useWorkspace()
const username = ref('')
const password = ref('')
const links = [
  { name: 'chat', label: '知识问答', icon: MessagesSquare },
  { name: 'library', label: '知识库', icon: FolderOpen },
  { name: 'retrieval', label: '检索测试', icon: Search },
  { name: 'system', label: '运行状态', icon: Activity },
]
onMounted(async () => { await workspace.refreshUser(); await workspace.refreshHealth() })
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
      <header><div class="crumb"><span>工作空间</span><span class="slash" aria-hidden="true">/</span><strong>{{ route.meta.title }}</strong></div><div class="header-tools"><span v-if="workspace.user" class="user-chip">{{ workspace.user.username }} · {{ workspace.user.role }}</span><button v-if="workspace.user?.auth_enabled" class="button ghost" @click="workspace.logout">退出登录</button><span class="environment"><i></i>本地环境</span></div></header>
      <RouterView />
    </main>
    <div v-if="workspace.authRequired" class="auth-backdrop">
      <form class="auth-card" @submit.prevent="workspace.login(username, password)">
        <span class="auth-mark"><Layers :size="20" /></span>
        <p class="nav-label">安全访问</p><h1>登录知库</h1><p class="auth-copy">使用企业账号继续访问知识工作台。</p>
        <label>用户名<input v-model="username" class="field" autocomplete="username" required maxlength="100" /></label>
        <label>密码<input v-model="password" class="field" type="password" autocomplete="current-password" required maxlength="200" /></label>
        <p v-if="workspace.authError" class="notice error" role="alert">{{ workspace.authError }}</p>
        <button class="button primary" type="submit" :disabled="workspace.authBusy">{{ workspace.authBusy ? '正在登录…' : '登录' }}</button>
      </form>
    </div>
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
.header-tools { display:flex; align-items:center; gap:13px; } .user-chip { color:#777a85; font-size:11px; }
.slash { color:#c6c6ce; }
.environment { color:#858994; font-size:11px; display:flex; align-items:center; gap:7px; }
.environment i { width:6px; height:6px; border-radius:50%; background:#43a77d; }
.auth-backdrop { position:fixed; inset:0; z-index:20; display:grid; place-items:center; padding:18px; background:#27243466; backdrop-filter:blur(5px); }
.auth-card { width:min(100%,390px); padding:28px; background:#fff; border:1px solid #eeedf2; border-radius:18px; box-shadow:0 24px 70px #17152238; }
.auth-mark { width:40px;height:40px;display:grid;place-items:center;margin-bottom:18px;border-radius:13px;background:var(--accent);color:#fff; }
.auth-card .nav-label { margin:0 0 5px; } .auth-card h1 { margin:0; font-size:24px; letter-spacing:-.04em; } .auth-copy { margin:6px 0 20px; color:var(--muted); font-size:12px; }
.auth-card label { display:block; margin:12px 0; color:#626671; font-size:11px; font-weight:650; } .auth-card input { display:block; margin-top:5px; }
.auth-card .button { width:100%; margin-top:8px; }
@media(max-width:740px) {
  .shell { display:block; } .rail { height:auto; position:static; padding:11px 13px 9px; border-right:0; border-bottom:1px solid var(--line); }
  .brand { margin:0 0 9px; font-size:16px; } .brand span { width:31px; height:31px; border-radius:10px; }
  .brand small { display:inline; margin-left:8px; }
  .nav-label,.health-card { display:none; }
  nav { grid-template-columns:repeat(4,minmax(0,1fr)); gap:3px; }
  nav a { justify-content:center; gap:5px; padding:5px 1px; min-height:37px; font-size:11px; }
  nav svg { width:14px; flex:none; } .crumb { min-height:42px; } header { min-height:43px; padding-inline:16px; } .user-chip { display:none; } .header-tools { gap:5px; } .header-tools .button { min-height:30px; padding:4px 6px; font-size:10px; }
}
@media(max-width:350px) { nav svg { display:none; } }
</style>
