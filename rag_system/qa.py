from __future__ import annotations

import re
from typing import Any


REFUSAL = "知识库中暂未找到足够相关的内容，请换一种问法或先导入更多企业文档。"


def extractive_answer(results: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    if not results:
        return REFUSAL, []
    primary = results[0]
    claims = [{"text": primary["text"].strip(), "citation_ids": [primary["chunk_uid"]]}]
    answer = "根据知识库检索结果：" + claims[0]["text"]
    return answer, claims
