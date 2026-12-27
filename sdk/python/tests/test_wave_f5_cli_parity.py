import argparse
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
SDK_PYTHON = REPO_ROOT / "sdk" / "python"
if str(SDK_PYTHON) not in sys.path:
    sys.path.insert(0, str(SDK_PYTHON))

from eschaton import cli as eschaton_cli
from thanaton import cli as thanaton_cli


class _FakeResp:
    def __init__(self, status_code: int, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = json.dumps(payload) if not isinstance(payload, str) else payload

    def json(self):
        return self._payload


class TestWaveF5EschatonAdminCLI(unittest.TestCase):
    def test_admin_tenants_fails_closed_without_admin_secret(self):
        args = argparse.Namespace(action="tenants", json=True)
        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(eschaton_cli, "ADMIN_KEY", ""), \
             mock.patch.object(eschaton_cli, "MASTER_KEY", ""):
            err = io.StringIO()
            with redirect_stderr(err):
                with self.assertRaises(SystemExit) as cm:
                    eschaton_cli.cmd_gateway(args)
            self.assertEqual(cm.exception.code, 1)
            self.assertIn("X-Admin-Secret", err.getvalue())

    def test_admin_tenants_hits_billing_tenants_with_x_admin_secret(self):
        captured = {}

        def fake_get(url, headers=None, timeout=30):
            captured["url"] = url
            captured["headers"] = headers or {}
            return _FakeResp(200, {"tenants": [{"slug": "acme", "name": "Acme", "balance_credits": 5000, "is_active": True}]})

        args = argparse.Namespace(action="tenants", json=True)
        with mock.patch.dict(os.environ, {"NEPHIS_ADMIN_SECRET": "adm-secret-test"}, clear=False), \
             mock.patch.object(eschaton_cli, "http_get", side_effect=fake_get):
            out = io.StringIO()
            with redirect_stdout(out):
                eschaton_cli.cmd_gateway(args)

        self.assertTrue(captured["url"].endswith("/v1/admin/billing/tenants"), captured["url"])
        self.assertNotIn("/api/master/overview", captured["url"])
        self.assertEqual(captured["headers"].get("X-Admin-Secret"), "adm-secret-test")
        parsed = json.loads(out.getvalue())
        self.assertEqual(parsed[0]["slug"], "acme")

    def test_admin_keys_hits_billing_tenants_and_flattens_keys(self):
        captured = {}

        def fake_get(url, headers=None, timeout=30):
            captured["url"] = url
            captured["headers"] = headers or {}
            return _FakeResp(200, {
                "tenants": [
                    {"slug": "acme", "keys": [{"key_prefix": "nephis_live_abc", "name": "ci", "is_active": True}]}
                ]
            })

        args = argparse.Namespace(action="keys", json=True)
        with mock.patch.dict(os.environ, {"NEPHIS_ADMIN_SECRET": "adm-secret-test"}, clear=False), \
             mock.patch.object(eschaton_cli, "http_get", side_effect=fake_get):
            out = io.StringIO()
            with redirect_stdout(out):
                eschaton_cli.cmd_gateway(args)

        self.assertTrue(captured["url"].endswith("/v1/admin/billing/tenants"))
        self.assertEqual(captured["headers"].get("X-Admin-Secret"), "adm-secret-test")
        parsed = json.loads(out.getvalue())
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["tenant_slug"], "acme")
        self.assertEqual(parsed[0]["key_prefix"], "nephis_live_abc")

    def test_admin_topup_hits_gateway_tenant_credits_with_x_admin_secret(self):
        captured = {}

        def fake_post(url, json_data, headers=None, timeout=15):
            captured["url"] = url
            captured["json_data"] = json_data
            captured["headers"] = headers or {}
            return _FakeResp(200, {"previous_balance": 1000, "new_balance": 6000})

        args = argparse.Namespace(action="topup", tenant_id="ten_123", amount=5000, reason="audit", json=True)
        with mock.patch.dict(os.environ, {"NEPHIS_ADMIN_SECRET": "adm-secret-test"}, clear=False), \
             mock.patch.object(eschaton_cli, "http_post", side_effect=fake_post):
            out = io.StringIO()
            with redirect_stdout(out):
                eschaton_cli.cmd_gateway(args)

        self.assertTrue(captured["url"].endswith("/v1/admin/tenant/credits"), captured["url"])
        self.assertNotIn("/api/master/adjust-credits", captured["url"])
        self.assertEqual(captured["headers"].get("X-Admin-Secret"), "adm-secret-test")
        self.assertEqual(captured["json_data"]["tenant_id"], "ten_123")
        self.assertEqual(captured["json_data"]["amount"], 5000)
        self.assertTrue(captured["json_data"]["invoice_id"].startswith("cli-topup-"))
        parsed = json.loads(out.getvalue())
        self.assertEqual(parsed["new_balance"], 6000)


class TestWaveF5ThanatonBillingCLI(unittest.TestCase):
    def test_cmd_billing_routes_through_thanaton_client_and_honors_json_flag(self):
        fake_client = mock.MagicMock()
        fake_client._request.return_value = {
            "tenant_id": "t_1",
            "tier": "pro",
            "balance_credits": 25000,
        }
        args = argparse.Namespace(action="wallet", json=True)
        with mock.patch.object(thanaton_cli, "get_client", return_value=fake_client):
            out = io.StringIO()
            with redirect_stdout(out):
                thanaton_cli.cmd_billing(args)

        fake_client._request.assert_called_once_with("GET", "/api/v1/billing/wallet")
        raw = out.getvalue()
        self.assertNotIn("======", raw)
        parsed = json.loads(raw)
        self.assertEqual(parsed["balance_credits"], 25000)
        # Verify deterministic sort_keys=True JSON output
        self.assertEqual(raw.strip(), json.dumps(parsed, indent=2, sort_keys=True))

    def test_cmd_billing_honors_nephis_json_env_var_on_all_actions(self):
        cases = [
            ("plans", argparse.Namespace(action="plans", json=False), "GET", "/api/v1/billing/plans", None, {"plans": [{"id": "pro"}]}),
            ("topup", argparse.Namespace(action="topup", amount=10.0, json=False), "POST", "/api/v1/billing/topup", {"amount_usd": 10.0}, {"credits_added": 50000}),
            ("checkout", argparse.Namespace(action="checkout", plan="tier_pro", json=False), "POST", "/api/v1/billing/checkout", {"plan": "tier_pro"}, {"session_id": "cs_1"}),
            ("invoices", argparse.Namespace(action="invoices", json=False), "GET", "/api/v1/billing/invoices", None, {"invoices": []}),
        ]
        for name, args, method, path, body, payload in cases:
            with self.subTest(action=name):
                fake_client = mock.MagicMock()
                fake_client._request.return_value = payload
                with mock.patch.dict(os.environ, {"NEPHIS_JSON": "1"}, clear=False), \
                     mock.patch.object(thanaton_cli, "get_client", return_value=fake_client):
                    out = io.StringIO()
                    with redirect_stdout(out):
                        thanaton_cli.cmd_billing(args)
                if body is None:
                    fake_client._request.assert_called_once_with(method, path)
                else:
                    fake_client._request.assert_called_once_with(method, path, body=body)
                self.assertEqual(json.loads(out.getvalue()), payload)


class TestWaveF5DocsAndConsoleContracts(unittest.TestCase):
    def test_mnemon_man_has_no_dropped_pitr_flags(self):
        for rel in ("cli/mnemon_man.py", "sdk/python/mnemon/man.py"):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("--as-of-lsn", txt, f"{rel} still documents dropped --as-of-lsn")
            self.assertNotIn("--lsn", txt, f"{rel} still documents dropped --lsn")

    def test_cli_readme_has_no_stale_sdk_cli_paths(self):
        txt = (REPO_ROOT / "cli/README.md").read_text(encoding="utf-8")
        self.assertNotIn("sdk/cli/", txt)
        self.assertIn("python3 cli/thanaton", txt)
        self.assertIn("python3 cli/mnemon", txt)

    def test_console_copy_button_honest_states_and_wiring(self):
        console_cb = (REPO_ROOT / "examples/console/src/components/ui/CopyButton.tsx").read_text(encoding="utf-8")
        self.assertIn("Copied!", console_cb)
        self.assertIn("Copy Failed", console_cb)

        admin_cb = (REPO_ROOT / "new-portal-v2/admin/src/components/CopyButton.tsx").read_text(encoding="utf-8")
        self.assertIn("Copied!", admin_cb)
        self.assertIn("Copy Failed", admin_cb)

        api_keys_page = (REPO_ROOT / "examples/console/src/pages/ApiKeysQuotaPage.tsx").read_text(encoding="utf-8")
        self.assertIn("CopyButton", api_keys_page)

        docs_page = (REPO_ROOT / "examples/console/src/pages/DocsPage.tsx").read_text(encoding="utf-8")
        self.assertIn("CopyButton", docs_page)
        self.assertNotIn("navigator.clipboard.writeText", docs_page)


if __name__ == "__main__":
    unittest.main()
