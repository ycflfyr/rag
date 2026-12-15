import { createRouter, createWebHashHistory } from 'vue-router'
import Chat from '../views/Chat/ChatView.vue'
import Library from '../views/KnowledgeBase/KnowledgeView.vue'
import DocumentDetail from '../views/KnowledgeBase/DocumentDetail.vue'
import Retrieval from '../views/RetrievalTest/RetrievalView.vue'
import System from '../views/SystemStatus/SystemView.vue'

export default createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', redirect: '/chat' },
    { path: '/chat', name: 'chat', component: Chat, meta: { title: '知识问答' } },
    { path: '/library', name: 'library', component: Library, meta: { title: '知识库' } },
    { path: '/library/:id', name: 'document-detail', component: DocumentDetail, meta: { title: '文档详情' } },
    { path: '/retrieval', name: 'retrieval', component: Retrieval, meta: { title: '检索测试' } },
    { path: '/system', name: 'system', component: System, meta: { title: '运行状态' } },
    { path: '/:pathMatch(.*)*', redirect: to => {
      const path = to.path.replace(/^\//, '')
      return ['chat', 'library', 'retrieval', 'system'].includes(path) ? '/' + path : '/chat'
    } },
  ],
  scrollBehavior: () => ({ top: 0 }),
})
