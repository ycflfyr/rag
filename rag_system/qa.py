from __future__ import annotations

import re
from typing import Any

def synthesize_answer(question: str, results: list[dict[str, Any]]) -> str:
    if not results:
        return "知识库中暂未找到足够相关的内容，请换一种问法或先导入更多企业文档。"
    # Keep the top retrieved chunk intact so numeric rules and other facts remain
    # traceable to the exact source excerpt returned with the answer.
    primary = results[0]["text"].strip()
    if len(primary) > 800:
        primary = primary[:800].rstrip() + "..."
    return "根据知识库检索结果：" + primary
