# 企业知识库 RAG 问答系统（MVP）

一个本地可运行、可直接演示的企业知识库问答系统，覆盖企业文档导入、知识库构建、检索问答和浏览器交互。

## 项目背景

企业内部制度、产品手册和 IT 支持文档通常分散在多个文件中，员工查找答案需要反复翻阅。本项目把文档统一导入并切分，建立本地检索索引，通过问题检索相关证据并返回来源，展示 RAG 的核心流程。

## 功能亮点

- 支持 `.txt`、`.md`，并可选导入 `.pdf`、`.docx`。
- DOCX 解析包含正文、表格、页眉与页脚；PDF 尽量保留页面布局并保留页码。扫描版 PDF 仍需 OCR 才能检索。
- 基于 TF-IDF 的本地检索，不依赖外部服务或 API Key。
- 回答附来源文件、片段编号、相关度及证据摘录。
- 浏览器页面支持上传、重建知识库、提问和查看引用。
- 包含员工手册、IT 支持、客户服务三份中文示例数据。

默认可使用本地原文摘录。服务端配置 `LLM_API_KEY` 或 `OPENAI_API_KEY` 后，可通过 OpenAI 兼容 Provider 生成带证据引用的回答。模型密钥只用于服务端环境。

## 架构组成

浏览器 / REST API -> FastAPI -> 文档解析 -> 文本分块 -> TF-IDF 本地索引 -> 检索证据与引用

`rag_system/ingestion.py` 负责解析和分块，`retriever.py` 负责索引与召回，`qa.py` 整理答案，`service.py` 编排知识库操作，`app.py` 提供 HTTP API。

## 快速启动

需要 Python 3.11 和 Node.js 22.12 或更高版本。当前工作台由 Vue 3、TypeScript、Vue Router 和 Pinia 实现。

Windows PowerShell：

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    Copy-Item .env.example .env
    npm --prefix frontend ci
    npm --prefix frontend run build
    uvicorn app:app --reload

macOS / Linux：

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env
    npm --prefix frontend ci
    npm --prefix frontend run build
    uvicorn app:app --reload

首页：http://127.0.0.1:8000 。API 文档：http://127.0.0.1:8000/docs 。若未手动构建索引，服务启动时会自动构建。

配置见 `.env.example`：`DOCS_DIR` 文档目录、`INDEX_PATH` 索引路径、`TOP_K` 返回片段数、`CHUNK_SIZE` 分块字符数、`CHUNK_OVERLAP` 分块重叠字符数。相对路径按项目目录解析。

真实模型在线冒烟测试需要在服务端 `.env` 或当前进程环境配置 `LLM_API_KEY`（或兼容变量 `OPENAI_API_KEY`），以及正确的 `LLM_BASE_URL`、`LLM_MODEL`。这会产生供应商费用，需显式确认后运行：

    python scripts/run_real_llm_acceptance.py --confirm-billable

脚本只保存模型/主机、耗时、可用 Token 用量、引用 ID 校验和预期短语校验，不保存密钥或答案正文。没有密钥时它会报告阻塞并且不发请求。

检索策略可用 `RETRIEVAL_STRATEGY=hybrid` 配置 TF-IDF 与 BM25 混合召回。RRF 作为实验策略支持 `rrf` 与 `rrf_rerank`，需先用 `python scripts/run_v3_retrieval.py --out tests/results/retrieval_rrf_experiment.json` 在固定基准上比较；当前实验显示 RRF 对无答案问题拒答不足，因此不推荐直接用作默认策略。企业问题集接入规范见 `tests/data/ENTERPRISE_EVAL_DATASET_GUIDE.md`。

开发时同时运行 FastAPI 和 `npm --prefix frontend run dev`，并打开 Vite 打印的地址（默认 `http://127.0.0.1:5173/ui/`）。开发代理默认转发到 `http://127.0.0.1:8000`，可在启动 Vite 前设置 `RAG_API_TARGET`。

浏览器回归先完成构建，再从已激活 Python 虚拟环境的终端运行 `npm --prefix frontend exec -- playwright install chromium` 及 `npm --prefix frontend run test:e2e`。Playwright 默认启动独立的临时知识库。使用本机 Edge 时可设置 `RAG_BROWSER_CHANNEL=msedge`。若虚拟环境未激活，可通过 `RAG_TEST_PYTHON` 指定其 Python 可执行文件。`npm --prefix frontend run test:e2e:streaming` 会启动独立的本地 OpenAI 兼容慢速流服务，专门验收浏览器停止生成、上游取消及中断状态持久化，不会连接外部模型。

## 演示步骤

1. 打开首页，确认三份示例文档已列出。
2. 点击“重建知识库”，展示文档数和片段数。
3. 依次提问“年假需要提前多久申请？”、“公司的密码有哪些安全要求？”、“P1 级故障的响应时间是多少？”、“如何申请办公设备？”。讲解答案与证据来源。
4. 选择一个 `.txt` 或 `.md` 文件导入，重建知识库，再询问该文件中的独特内容，观察引用变化。
5. 展示 `/docs` 中的 API，说明页面使用同一组后端接口。

可用问题：年假提前多久申请？密码有哪些安全要求？P1 故障响应时限是多少？如何申请办公设备？普通客户咨询多久回复？

## API 示例

PowerShell：

    Invoke-RestMethod http://127.0.0.1:8000/api/health
    Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/knowledge/rebuild
    Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/ask -ContentType 'application/json' -Body '{"question":"年假需要提前多久申请？"}'

也可以运行 `python scripts/ask.py "年假需要提前多久申请？"` 在终端提问。

## 运行效果

问答响应包含 `question`、`answer`、`sources`。来源中有原文件名、片段编号、匹配度和证据摘录，便于讲解可追溯性。

## 目录结构

- `app.py`：FastAPI 入口与 API
- `rag_system/`：配置、解析、检索、问答和服务编排
- `scripts/`：构建索引与终端问答
- `frontend/`：Vue 工作台、依赖锁定、构建和浏览器测试
- `static/`：迁移前界面源文件，用于历史对比
- `data/documents/`：示例企业文档
- `data/index/`：运行时索引，不提交到 Git
- `.env.example`、`requirements.txt`、`.gitignore`：配置、依赖和仓库忽略规则

## 可扩展方向

- 以中文 embedding（如 BGE）替代 TF-IDF，并接入 Chroma、Milvus、pgvector 或 Elasticsearch。
- 在问答层接入企业批准的 LLM，要求答案严格基于证据并保留引用。
- 增加部门和密级权限过滤、企业网盘同步、增量更新及索引版本管理。
- 增加检索评测集、答案反馈、审计日志、身份认证、数据库和容器化部署。

## GitHub 发布

初始化并创建提交：`git init`、`git add .`、`git commit -m "feat: bootstrap enterprise knowledge base RAG demo"`。设置目标仓库为 `origin` 后，将分支命名为 `main` 并执行 `git push -u origin main`。

仓库地址和 GitHub 凭证需要由使用者提供或在本机配置。本项目不包含密钥；若当前环境没有对应权限，请提供目标仓库 URL 并完成 `gh auth login` 或配置 SSH/HTTPS 凭证后推送。
