from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from fastapi import HTTPException

from rag_system.auth import AuthManager, AuthenticationError, AuthorizationError, Principal
from rag_system.config import settings
from rag_system.service import KnowledgeBaseService


class AuthManagerTests(unittest.TestCase):
    def setUp(self):
        self.auth = AuthManager(True, "unit-test-secret-with-at-least-32-bytes", 
                                "reader:read-pass:viewer,writer:write-pass:editor,root:root-pass:admin", 60)

    def test_authentication_roles_tampering_and_expiry(self):
        viewer = self.auth.authenticate("reader", "read-pass")
        self.assertEqual(viewer, Principal("reader", "viewer"))
        self.auth.require(viewer, "viewer")
        with self.assertRaises(AuthorizationError):
            self.auth.require(viewer, "editor")
        self.auth.require(self.auth.authenticate("writer", "write-pass"), "editor")
        self.auth.require(self.auth.authenticate("root", "root-pass"), "admin")
        with self.assertRaises(AuthenticationError):
            self.auth.authenticate("reader", "wrong")
        token = self.auth.issue(viewer)
        self.assertEqual(self.auth.verify(token), viewer)
        with self.assertRaises(AuthenticationError):
            self.auth.verify(token + "x")
        expiring = AuthManager(True, "unit-test-secret-with-at-least-32-bytes", "reader:read-pass:viewer", 1)
        expiring_token = expiring.issue(viewer)
        with patch("rag_system.auth.time.time", return_value=10**10):
            with self.assertRaises(AuthenticationError):
                expiring.verify(expiring_token)

    def test_enabled_auth_rejects_weak_secret(self):
        with self.assertRaises(ValueError):
            AuthManager(True, "short", "reader:read-pass:viewer")
        with self.assertRaises(ValueError):
            AuthManager(True, "unit-test-secret-with-at-least-32-bytes", "")


class AuthRoutePolicyTests(unittest.TestCase):
    def test_route_policy_rejects_viewer_and_accepts_editor(self):
        import app as api_module
        auth = AuthManager(True, "route-test-secret-with-at-least-32-bytes", 
                           "reader:read-pass:viewer,writer:write-pass:editor")
        auth_patch = patch("app.auth", auth)
        auth_patch.start()
        self.addCleanup(auth_patch.stop)
        viewer = api_module.login(api_module.LoginRequest(username="reader", password="read-pass"))
        editor = api_module.login(api_module.LoginRequest(username="writer", password="write-pass"))
        self.assertEqual(viewer["user"]["role"], "viewer")
        self.assertEqual(editor["user"]["role"], "editor")
        read_only = api_module.require_role("viewer")
        write_access = api_module.require_role("editor")
        self.assertEqual(read_only(Principal("reader", "viewer")).username, "reader")
        with self.assertRaises(HTTPException) as denied:
            write_access(Principal("reader", "viewer"))
        self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(write_access(Principal("writer", "editor")).username, "writer")


class VersionRecoveryTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.config = replace(settings, docs_dir=Path(folder) / "docs", index_path=Path(folder) / "index", llm_enabled=False)
        self.config.ensure_dirs()
        self.service = KnowledgeBaseService(self.config)
        self.path = self.service.add_uploaded_file("restore.md", "版本一：青云楼。".encode())
        self.service.rebuild()
        self.identifier = self.service.list_documents()[0]["id"]
        self.service.update_document(self.identifier, "版本二：紫云楼。".encode(), 1)

    def test_restore_publishes_new_version_and_replaces_index(self):
        result = self.service.restore_document_version(self.identifier, 1, 2)
        self.assertEqual(result["version"], 3)
        self.assertIn("青云楼", result["content"])
        self.assertTrue(self.service.candidates("青云楼", 5))
        self.assertFalse(any("紫云楼" in item["text"] for item in self.service.candidates("紫云楼", 5)))
        versions = self.service.document_versions(self.identifier)
        self.assertEqual([item["version"] for item in versions], [3, 2, 1])
        fresh = KnowledgeBaseService(self.config)
        self.assertEqual(fresh.document_detail(self.identifier)["version"], 3)
        self.assertTrue(all("紫云楼" not in item["text"] for item in fresh.candidates("紫云楼", 5)))

    def test_restore_index_failure_keeps_current_file_and_index(self):
        with patch("rag_system.retriever.TfidfRetriever.save", side_effect=OSError("storage unavailable")):
            with self.assertRaises(OSError):
                self.service.restore_document_version(self.identifier, 1, 2)
        self.assertIn("紫云楼", self.path.read_text(encoding="utf-8"))
        self.assertTrue(self.service.candidates("紫云楼", 5))
        self.assertFalse(any("青云楼" in item["text"] for item in self.service.candidates("青云楼", 5)))
        self.assertEqual(self.service.document_detail(self.identifier)["version"], 2)

    def test_restore_rejects_stale_expected_version(self):
        with self.assertRaises(ValueError):
            self.service.restore_document_version(self.identifier, 1, 1)
        self.assertIn("紫云楼", self.path.read_text(encoding="utf-8"))
        self.assertEqual(self.service.document_detail(self.identifier)["version"], 2)

    def test_consistency_reports_external_change_and_rebuild_recovers(self):
        self.assertTrue(self.service.index_consistency()["consistent"])
        self.path.write_text("外部编辑：白桦楼。", encoding="utf-8")
        report = self.service.index_consistency()
        self.assertFalse(report["consistent"])
        self.assertEqual(report["changed_on_disk"], ["restore.md"])
        self.assertFalse(self.service.candidates("紫云楼", 5))  # stale index is never served
        self.service.rebuild()
        self.assertTrue(self.service.index_consistency()["consistent"])
        self.assertTrue(self.service.candidates("白桦楼", 5))


if __name__ == "__main__":
    unittest.main()
