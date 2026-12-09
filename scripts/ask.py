from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag_system.service import KnowledgeBaseService

if __name__ == "__main__":
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        raise SystemExit("用法：python scripts/ask.py 年假需要提前多久申请？")
    print(json.dumps(KnowledgeBaseService().ask(question), ensure_ascii=False, indent=2))
