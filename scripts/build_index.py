from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag_system.service import KnowledgeBaseService

if __name__ == "__main__":
    result = KnowledgeBaseService().rebuild()
    print(f"知识库构建完成：{result['documents']} 个文档，{result['chunks']} 个片段")
    print(f"索引文件：{result['index_path']}")
