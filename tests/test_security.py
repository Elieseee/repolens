"""Tests for redacted secret detection and dangerous code sink scanning."""

from __future__ import annotations

import unittest

from repolens.security import redact_value, scan_file_security, shannon_entropy


class SecurityTests(unittest.TestCase):
    def test_detects_and_redacts_aws_key(self) -> None:
        fake_key = "AKIA" + "0123456789ABCDEF"
        content = f'aws_id = "{fake_key}"\n'
        findings = scan_file_security(content, "config.py", "Python")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule_id, "SEC001")
        self.assertEqual(findings[0].severity, "CRITICAL")
        self.assertNotIn(fake_key, findings[0].snippet)
        self.assertIn("***", findings[0].snippet)

    def test_detects_and_redacts_github_token(self) -> None:
        fake_token = "ghp_" + "A1b2C3d4E5" * 3
        findings = scan_file_security(f"TOKEN = '{fake_token}'\n", "app.py", "Python")
        self.assertTrue(any(f.rule_id == "SEC002" for f in findings))
        for finding in findings:
            self.assertNotIn(fake_token, finding.snippet)

    def test_detects_private_key_header(self) -> None:
        header = "-----BEGIN RSA " + "PRIVATE KEY-----"
        findings = scan_file_security(header + "\n", "key.pem", "Plain Text")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule_id, "SEC003")

    def test_detects_provider_api_key(self) -> None:
        fake_api_key = "sk-" + "proj-" + "AbCdEfGhIjKlMnOpQrStUvWx"
        findings = scan_file_security(f'k = "{fake_api_key}"\n', "client.py", "Python")
        self.assertTrue(any(f.rule_id == "SEC004" for f in findings))
        for finding in findings:
            self.assertNotIn(fake_api_key, finding.snippet)

    def test_ignores_placeholders(self) -> None:
        content = 'password = "your_example_password_here"\napi_key = "${API_KEY}"\n'
        findings = scan_file_security(content, "settings.py", "Python")
        self.assertEqual(findings, ())

    def test_inline_suppression_skips_line(self) -> None:
        fake_key = "AKIA" + "0123456789ABCDEF"
        content = f'aws_id = "{fake_key}"  # repolens-ignore\n'
        self.assertEqual(scan_file_security(content, "fixture.py", "Python"), ())

    def test_detects_dangerous_code_sinks_only_in_code(self) -> None:
        snippet = "result = " + "ev" + "al(user_input)\n"
        code_findings = scan_file_security(snippet, "runner.py", "Python")
        self.assertTrue(any(f.rule_id == "SEC101" for f in code_findings))
        doc_findings = scan_file_security(snippet, "README.md", "Markdown")
        self.assertEqual(doc_findings, ())

    def test_ignores_regexp_dot_exec_method_call(self) -> None:
        ts_line = "const match = KEY_RE." + "ex" + "ec(trimmed);\n"
        self.assertEqual(scan_file_security(ts_line, "parser.ts", "TypeScript"), ())

    def test_entropy_and_redaction_helpers(self) -> None:
        self.assertGreater(shannon_entropy("aB3$xY9!mN2@pQ7&kL5*"), 4.0)
        self.assertEqual(shannon_entropy(""), 0.0)
        self.assertEqual(redact_value("short"), "***")
        self.assertEqual(redact_value("abcdefgh"), "ab***gh")
        self.assertEqual(redact_value("abcdefghijklmnop"), "abcd***nop")


if __name__ == "__main__":
    unittest.main()
