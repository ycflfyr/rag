from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rag_system.config import settings
from rag_system.documents import DuplicateDocument
from rag_system.service import KnowledgeBaseService


class DocumentLifecycleTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.config = replace(settings, docs_dir=Path(folder) / "docs", index_path=Path(folder) / "index",
                              llm_enabled=False)
        self.config.ensure_dirs()
        self.service = KnowledgeBaseService(self.config)
        self.service.rebuild()

    def test_duplicate_parse_and_index_lifecycle(self):
        payload = "设备巡检位于七号楼。".encode()
        self.service.add_uploaded_file("a.txt", payload)
        with self.assertRaises(DuplicateDocument):
            self.service.add_uploaded_file("b.txt", payload)
        self.service.add_uploaded_file("broken.txt", b"\xff")
        docs = {row["name"]: row for row in self.service.list_documents()}
        self.assertEqual(docs["a.txt"]["index_status"], "unindexed")
        self.assertIn("UTF-8", docs["broken.txt"]["parse_error"])
        result = self.service.rebuild()
        self.assertEqual((result["documents"], result["chunks"], len(result["parse_errors"])), (1, 1, 1))
        info = self.service.document_detail(docs["a.txt"]["id"])
        self.assertEqual(info["index_status"], "indexed")
        self.assertIn("七号楼", info["chunks"][0]["text"])
        self.service.delete_document(info["id"])
        self.assertFalse(self.service.candidates("设备巡检", 5))
        self.assertFalse(KnowledgeBaseService(self.config).candidates("设备巡检", 5))

    def test_delete_rollback_and_restart_recovery(self):
        path = self.service.add_uploaded_file("a.txt", "设备巡检位于七号楼。".encode())
        self.service.rebuild()
        identifier = self.service.list_documents()[0]["id"]
        with patch("rag_system.retriever.TfidfRetriever.save", side_effect=OSError):
            with self.assertRaises(OSError):
                self.service.delete_document(identifier)
        self.assertTrue(path.is_file())
        self.assertTrue(self.service.candidates("设备巡检", 5))
        path.rename(path.with_name(".a.txt.deleting"))
        fresh = KnowledgeBaseService(self.config)
        self.assertTrue(fresh.candidates("设备巡检", 5))
        self.assertTrue(path.is_file())

    def test_document_versions_update_index_and_preserve_old_snapshot_on_failure(self):
        path = self.service.add_uploaded_file("guide.md", "巡检位置是七号楼。".encode())
        self.service.rebuild()
        identifier = self.service.list_documents()[0]["id"]
        initial = self.service.document_detail(identifier)
        self.assertEqual(initial["content"], "巡检位置是七号楼。")
        self.assertEqual(initial["version"], 1)
        old_hash = initial["content_hash"]
        with patch("rag_system.retriever.TfidfRetriever.save") as save:
            unchanged = self.service.update_document(identifier, path.read_bytes(), 1)
            save.assert_not_called()
        self.assertEqual(unchanged["version"], 1)
        self.assertEqual(unchanged["content_hash"], old_hash)
        with patch("rag_system.retriever.TfidfRetriever.save", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.service.update_document(identifier, "巡检位置改为八号楼。".encode(), 1)
        self.assertIn("七号楼", path.read_text(encoding="utf-8"))
        self.assertTrue(self.service.candidates("巡检位置 七号楼", 5))
        updated = self.service.update_document(identifier, "巡检位置改为八号楼。".encode(), 1)
        self.assertEqual(updated["version"], 2)
        self.assertTrue(all("七号楼" not in hit["text"] for hit in self.service.candidates("巡检位置 七号楼", 5)))
        self.assertTrue(self.service.candidates("巡检位置 八号楼", 5))
        self.assertEqual([item["version"] for item in self.service.document_versions(identifier)], [2, 1])
        fresh = KnowledgeBaseService(self.config)
        self.assertEqual(fresh.document_detail(identifier)["version"], 2)
        self.assertTrue(all("七号楼" not in hit["text"] for hit in fresh.candidates("巡检位置 七号楼", 5)))

    def test_parallel_updates_only_one_version_is_published(self):
        self.service.add_uploaded_file("parallel.md", "初始楼宇。".encode())
        self.service.rebuild()
        identifier = self.service.list_documents()[0]["id"]
        def update(text):
            try:
                return self.service.update_document(identifier, text.encode(), 1)["version"]
            except ValueError as error:
                return type(error).__name__
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(update, ("青云楼。", "紫云楼。")))
        self.assertEqual(sorted(map(str, results)), ["2", "DocumentVersionConflict"])
        detail = KnowledgeBaseService(self.config).document_detail(identifier)
        self.assertEqual(detail["version"], 2)
        self.assertEqual(len(detail["chunks"]), 1)
        self.assertEqual(detail["content"], detail["chunks"][0]["text"])

    def test_pending_version_recovers_only_published_index(self):
        self.service.add_uploaded_file("pending.md", "首版。".encode())
        self.service.rebuild()
        identifier = self.service.list_documents()[0]["id"]
        updated = self.service.update_document(identifier, "第二版。".encode(), 1)
        with self.service._version_db() as db:
            db.execute("DELETE FROM document_versions WHERE document_id=? AND version=2", (identifier,))
            db.execute("INSERT INTO pending_document_versions VALUES (?,?,?,?,?)",
                       (identifier, "pending.md", 2, updated["content_hash"], updated["updated_at"]))
        fresh = KnowledgeBaseService(self.config)
        self.assertEqual(fresh.document_detail(identifier)["version"], 2)
        self.assertEqual([item["version"] for item in fresh.document_versions(identifier)], [2, 1])
        with fresh._version_db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM pending_document_versions").fetchone()[0], 0)

    def test_index_publish_failure_restores_document_and_restart(self):
        path = self.service.add_uploaded_file("publish.md", "原始证据。".encode())
        self.service.rebuild()
        identifier = self.service.list_documents()[0]["id"]
        original_replace = Path.replace
        def fail_candidate(source, destination):
            if source.name.endswith(".candidate"):
                raise OSError("index publish failed")
            return original_replace(source, destination)
        with patch.object(Path, "replace", fail_candidate):
            with self.assertRaises(OSError):
                self.service.update_document(identifier, "新证据。".encode(), 1)
        fresh = KnowledgeBaseService(self.config)
        self.assertEqual(fresh.document_detail(identifier)["content"], "原始证据。")
        self.assertEqual(fresh.document_detail(identifier)["version"], 1)
        self.assertTrue(all("新证据" not in hit["text"] for hit in fresh.candidates("原始证据", 5)))
        self.assertEqual(path.read_text(encoding="utf-8"), "原始证据。")

    def test_external_rebuild_does_not_create_managed_version(self):
        path = self.service.add_uploaded_file("external.md", "原文。".encode())
        self.service.rebuild()
        identifier = self.service.list_documents()[0]["id"]
        self.assertEqual(self.service.document_detail(identifier)["version"], 1)
        path.write_text("外部变更。", encoding="utf-8")
        self.service.rebuild()
        fresh = KnowledgeBaseService(self.config)
        self.assertEqual([item["version"] for item in fresh.document_versions(identifier)], [1])
        with self.assertRaises(ValueError):
            fresh.update_document(identifier, "在线修改。".encode(), 1)

    def test_update_optimistic_lock_rejects_stale_version_and_delete_clears_history(self):
        self.service.add_uploaded_file("guide.txt", "旧内容。".encode())
        self.service.rebuild()
        identifier = self.service.list_documents()[0]["id"]
        self.service.update_document(identifier, "新内容。".encode(), 1)
        with self.assertRaises(ValueError):
            self.service.update_document(identifier, "再次修改。".encode(), 1)
        self.service.delete_document(identifier)
        with self.assertRaises(FileNotFoundError):
            self.service.document_versions(identifier)

    def test_pdf_and_docx_content_preview_and_version_upload(self):
        from docx import Document
        from pypdf import PdfWriter
        doc = Document()
        doc.add_paragraph("设备放在东楼。")
        first = Path(self.config.docs_dir) / "guide.docx"
        doc.save(first)
        self.service.rebuild()
        identifier = next(row["id"] for row in self.service.list_documents() if row["name"] == "guide.docx")
        self.assertIn("东楼", self.service.document_detail(identifier)["content"])
        doc2 = Document()
        doc2.add_paragraph("设备放在西楼。")
        second = Path(self.config.docs_dir) / "replacement.docx"
        doc2.save(second)
        replacement = second.read_bytes()
        second.unlink()
        updated = self.service.update_document(identifier, replacement, 1, upload_version=True)
        self.assertEqual(updated["version"], 2)
        self.assertIn("西楼", updated["content"])
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        pdf = Path(self.config.docs_dir) / "sample.pdf"
        with pdf.open("wb") as target:
            writer.write(target)
        pdf_info = next(row for row in self.service.list_documents() if row["name"] == "sample.pdf")
        self.assertEqual(pdf_info["parse_status"], "failed")
        self.assertEqual(self.service.document_detail(pdf_info["id"])["content"], "")

    def test_docx_table_header_and_footer_text_are_indexed(self):
        from docx import Document
        doc = Document()
        doc.add_paragraph("差旅申请说明")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "项目"
        table.cell(0, 1).text = "审批时限"
        table.cell(1, 0).text = "差旅"
        table.cell(1, 1).text = "出发前 5 个工作日审批"
        doc.sections[0].header.paragraphs[0].text = "内部制度"
        doc.sections[0].footer.paragraphs[0].text = "文档编号 TR-01"
        path = Path(self.config.docs_dir) / "travel.docx"
        doc.save(path)
        chunks = self.service.rebuild()
        identifier = next(row["id"] for row in self.service.list_documents() if row["name"] == path.name)
        detail = self.service.document_detail(identifier)
        self.assertIn("出发前 5 个工作日审批", detail["content"])
        self.assertIn("内部制度", detail["content"])
        self.assertIn("文档编号 TR-01", detail["content"])
        self.assertGreaterEqual(chunks["chunks"], 1)

    def test_external_edit_is_rejected_without_overwriting(self):
        path = self.service.add_uploaded_file("outside.txt", "最初内容。".encode())
        self.service.rebuild()
        identifier = self.service.list_documents()[0]["id"]
        path.write_text("外部改动。", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.service.update_document(identifier, "在线修改。".encode(), 1)
        self.assertEqual(path.read_text(encoding="utf-8"), "外部改动。")
