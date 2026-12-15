# 文档管理实施与验收

日期：2026-12-15。测试在隔离的示例知识库中执行，未改动用户文档。

## 已实现

- `GET /api/documents/{id}` 返回真实文件内容、格式、大小、解析结果、切片、版本、索引状态与更新时间；`GET /api/documents/{id}/preview` 返回 PDF 原件。
- Vue 知识库列表可进入详情；Markdown 使用禁用原始 HTML 的 `markdown-it` 和 DOMPurify；TXT/DOCX 展示解析文本；PDF 使用浏览器内嵌预览，无文本 PDF 同时展示无法索引原因。
- MD/TXT 可在线编辑、保存或取消；所有格式可上传同格式新版本。未保存离开时确认，保存失败保留编辑内容。删除需确认，后端同步更新索引及版本记录。
- 上传检查同名与相同内容；解析失败展示原因；重建索引后刷新列表状态与真实索引统计。

## 实测

- 后端 `python -m unittest discover -s tests`：28/28 通过。
- `npm --prefix frontend run build`：TypeScript 检查与 Vite 生产构建通过。
- Playwright + Edge，隔离 HTTP 服务：16/16 通过；其中覆盖导入、查看、编辑、刷新后读取、上传新版本、删除及删除后检索、重复上传、冲突、失败重试、PDF/DOCX 预览和 Markdown XSS。详见 `E2E_TEST_REPORT.md`。

## 限制

- 当前无登录或角色权限；不能把无权限访问列为通过。
- PDF 内嵌预览依赖浏览器 PDF 查看器；自动化验证了 iframe、原件接口的 200 状态、MIME 类型与文件头，未逐页比对视觉渲染。
