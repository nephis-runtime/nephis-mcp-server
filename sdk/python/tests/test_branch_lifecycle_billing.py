"""Offline unit tests for lab branch lifecycle, TTL, billing fields, and delete_lab_branch."""

import os
import sys
import unittest
from unittest.mock import MagicMock

SDK_PY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SDK_PY_ROOT not in sys.path:
    sys.path.insert(0, SDK_PY_ROOT)

from thanaton._validation import _branch_payload  # noqa: E402
from thanaton.labs import LabsMixin  # noqa: E402


class _DummyLabClient(LabsMixin):
    def __init__(self):
        self._request = MagicMock(return_value={
            "lab_id": "lab_123",
            "name": "stu-1",
            "branch": "stu-1",
            "branch_kind": "persistent",
            "auto_delete": False,
            "ttl_seconds": 0,
            "opened_at": "2026-12-27T10:00:00Z",
            "expires_at": None,
            "branch_active_cr_per_min": 2,
            "branch_persistent_frozen_cr_per_min": 1,
        })


class TestBranchLifecycleBillingSDK(unittest.TestCase):
    def test_branch_payload_forwards_auto_delete_and_ttl_seconds(self):
        payload = _branch_payload(
            name="stu-1",
            auto_delete=False,
            ttl_seconds=0,
        )
        self.assertEqual(payload["name"], "stu-1")
        self.assertIs(payload["auto_delete"], False)
        self.assertEqual(payload["ttl_seconds"], 0)

        ephemeral = _branch_payload(
            name="stu-2",
            auto_delete=True,
            ttl_seconds=900,
        )
        self.assertIs(ephemeral["auto_delete"], True)
        self.assertEqual(ephemeral["ttl_seconds"], 900)

    def test_branch_payload_rejects_invalid_auto_delete_and_ttl_seconds(self):
        with self.assertRaises(ValueError):
            _branch_payload(name="stu-1", auto_delete="yes")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            _branch_payload(name="stu-1", ttl_seconds=-1)
        with self.assertRaises(ValueError):
            _branch_payload(name="stu-1", ttl_seconds=True)  # type: ignore[arg-type]

    def test_create_lab_branch_sends_lifecycle_options_and_preserves_response(self):
        client = _DummyLabClient()
        res = client.create_lab_branch(
            "lab_123",
            name="stu-1",
            auto_delete=False,
            ttl_seconds=0,
        )
        client._request.assert_called_once()
        method, path = client._request.call_args.args[:2]
        body = client._request.call_args.kwargs["body"]
        self.assertEqual(method, "POST")
        self.assertEqual(path, "/api/v1/labs/lab_123/branches")
        self.assertIs(body["auto_delete"], False)
        self.assertEqual(body["ttl_seconds"], 0)
        self.assertEqual(res["branch_kind"], "persistent")
        self.assertIsNone(res["expires_at"])
        self.assertEqual(res["branch_active_cr_per_min"], 2)
        self.assertEqual(res["branch_persistent_frozen_cr_per_min"], 1)

    def test_delete_lab_branch_calls_delete_and_rejects_main(self):
        client = _DummyLabClient()
        client._request.return_value = {"status": "deleted", "lab_id": "lab_123", "branch": "stu-1"}
        res = client.delete_lab_branch("lab_123", "stu-1")
        client._request.assert_called_once_with("DELETE", "/api/v1/labs/lab_123/branches/stu-1")
        self.assertEqual(res["status"], "deleted")

        with self.assertRaises(ValueError):
            client.delete_lab_branch("lab_123", "main")
        with self.assertRaises(ValueError):
            client.delete_lab_branch("", "stu-1")


if __name__ == "__main__":
    unittest.main()
