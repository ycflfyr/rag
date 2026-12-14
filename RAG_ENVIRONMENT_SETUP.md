# RAG 环境恢复与仓库治理报告

执行日期：2026-12-14

## 环境结果

- Python：3.11.9
- 项目虚拟环境：`.venv`
- `scikit-learn`：1.6.1
- FastAPI：0.115.6
- Uvicorn：0.34.0
- pypdf：5.1.0
- python-docx：1.1.2
- 精确版本锁定：`requirements.lock.txt`

实际使用位置：`rag_system/retriever.py` 导入 `TfidfVectorizer` 和 `cosine_similarity`。

安装与验证：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "import fastapi,sklearn,uvicorn,pypdf,docx; print(fastapi.__version__, sklearn.__version__, uvicorn.__version__)"
```

## 应用启动结果

`app.py` 导入通过；Uvicorn 启动通过；`/api/health` 返回 `status=ok`，知识库为 3 个文档、3 个片段。

## 远端状态

- 远端：`https://github.com/ycflfyr/rag.git`
- 远端 `main`：`b0ad855`
- 远端对象格式：SHA-256
- 当前本地仓库：SHA-1，`main` 为 `7c42d80`

已通过临时克隆验证远端可读、可提交、可推送，但未强制替换本地 `.git`。因此本地历史与远端历史尚未统一；远端完整兼容副本可通过重新克隆获得。

## 可复现结论

在具备 Python 3.11、网络访问和项目目录写权限的机器上，使用 `.venv` 和 `requirements.txt` 可复现环境；`requirements.lock.txt` 提供本次实际安装版本。
