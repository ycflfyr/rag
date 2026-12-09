from __future__ import annotations

import re
from typing import Any

def synthesize_answer(question: str, results: list[dict[str, Any]]) -> str:
    if not results:
        return "知识库中暂未找到足够相关的内容，请换一种问法或先导入更多企业文档。"
    terms = [term.lower() for term in re.findall(r"[\w\u4e00-\u9fff]+", question) if len(term) > 1]
    candidates = []
    for result in results:
        sentences = [part.strip() for part in re.split(r"(?<=[。！？!?\.!])\s*|\n+", result["text"]) if part.strip()]
        for sentence in sentences:
            hits = sum(term in sentence.lower() for term in terms)
            candidates.append((hits, float(result["score"]), sentence))
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    selected = list(dict.fromkeys(item[2] for item in candidates))[:3]
    return "根据知识库检索结果：" + " ".join(selected or [results[0]["text"]])
