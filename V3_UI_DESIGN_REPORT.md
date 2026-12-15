# V3 Vue 工作台交付报告

现有 `static/` 原生页面和旧截图保留为迁移对照。实际工作台入口为 `frontend/src/main.ts`，由 Vue 渲染。

| 目录 | 职责 |
| --- | --- |
| `frontend/src/views/` | Chat、KnowledgeBase、RetrievalTest、SystemStatus 独立单文件组件 |
| `frontend/src/layouts/`、`components/` | 统一导航、工作区布局、引用组件 |
| `frontend/src/router/`、`stores/` | Vue Router 路由与 Pinia 共享对话和运行状态 |
| `frontend/src/api/`、`types/` | Fetch API、基于浏览器上传进度事件的文件请求、TypeScript 类型 |
| `frontend/src/assets/` | 全局设计变量，视图布局使用组件作用域 CSS |

问答保留引用折叠与故障重试，增加复制和模型降级提示。知识库提供上传进度与重建反馈。检索测试展示两次参数下的召回、名次、分数、阈值状态和原文。运行状态展示实际 API、索引和 Provider 数据。桌面采用侧栏，窄屏采用顶部导航。

包依赖与版本锁定见 [package.json](frontend/package.json) 和 [package-lock.json](frontend/package-lock.json)。Playwright 仅用于开发验证。Vue 构建生成 `frontend/dist`。详见 [启动说明](README.md) 和 [测试报告](V3_TEST_REPORT.md)。
