"""Redacted secret exposure and dangerous code sink scanner."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from repolens.models import SecurityFinding

_IGNORE_MARKER = "repolens-ignore"

_PLACEHOLDER_MARKERS = (
    "example",
    "changeme",
    "placeholder",
    "your_",
    "your-",
    "dummy",
    "sample",
    "test",
    "xxx",
    "***",
    "${",
    "{{",
    "<",
)

_DOC_LANGUAGES = frozenset({"Markdown", "Plain Text", "reStructuredText"})

_ASSIGNMENT_VALUE_RE = re.compile(
    r"""(?i)(?:api_?key|secret(?:_?key)?|auth_?token|access_?token|private_?key|password|passwd)"""
    r"""\s*[:=]\s*["']([^"']{20,})["']"""
)


@dataclass(frozen=True)
class _Rule:
    rule_id: str
    title: str
    severity: str
    pattern: re.Pattern[str]
    recommendation: str
    is_secret: bool
    code_only: bool = False
    secret_group: int = 0


_RULES: tuple[_Rule, ...] = (
    _Rule(
        rule_id="SEC001",
        title="AWS Access Key ID",
        severity="CRITICAL",
        pattern=re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        recommendation="Revoke the key in IAM and load credentials from env vars or IAM roles.",
        is_secret=True,
    ),
    _Rule(
        rule_id="SEC002",
        title="GitHub Access Token",
        severity="CRITICAL",
        pattern=re.compile(
            r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b"
        ),
        recommendation="Revoke the token in GitHub Settings and store secrets in GitHub Secrets.",
        is_secret=True,
    ),
    _Rule(
        rule_id="SEC003",
        title="Private Key Material",
        severity="CRITICAL",
        pattern=re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"),
        recommendation="Remove the private key from source control, rotate it, and use a vault.",
        is_secret=True,
    ),
    _Rule(
        rule_id="SEC004",
        title="Cloud / AI Provider API Key",
        severity="CRITICAL",
        pattern=re.compile(
            r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b"
            r"|\bAIza[0-9A-Za-z_-]{35}\b"
            r"|\bsk_live_[0-9a-zA-Z]{24,}\b"
            r"|\bxox[baprs]-[0-9a-zA-Z-]{10,}\b"
        ),
        recommendation="Rotate the API key immediately and inject it via environment variables.",
        is_secret=True,
    ),
    _Rule(
        rule_id="SEC005",
        title="Hardcoded Credential Assignment",
        severity="HIGH",
        pattern=re.compile(
            r"""(?i)(?:password|passwd|api_?key|secret_?key|access_?token)"""
            r"""\s*[:=]\s*["']([^"']{8,})["']"""
        ),
        recommendation="Move credentials out of source files into environment variables or `.env`.",
        is_secret=True,
        secret_group=1,
    ),
    _Rule(
        rule_id="SEC007",
        title="Database URI With Embedded Credentials",
        severity="CRITICAL",
        pattern=re.compile(
            r"""(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)"""
            r"""://[^:\s/"']+:([^@\s/"']{4,})@"""  # repolens-ignore
        ),
        recommendation="Inject database credentials via env vars instead of embedding them.",
        is_secret=True,
        secret_group=1,
    ),
    _Rule(
        rule_id="SEC008",
        title="Hardcoded JWT Token",
        severity="HIGH",
        pattern=re.compile(
            r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"
        ),
        recommendation="Remove hardcoded JWTs and obtain short-lived tokens dynamically.",
        is_secret=True,
    ),
    _Rule(
        rule_id="SEC101",
        title="Dynamic Code Execution",
        severity="HIGH",
        pattern=re.compile(r"(?<!\.)\b(?:eval|exec)\s*\("),  # repolens-ignore
        recommendation="Replace dynamic code execution with safe parsers or explicit dispatch.",
        is_secret=False,
        code_only=True,
    ),
    _Rule(
        rule_id="SEC102",
        title="Shell Injection Risk",
        severity="HIGH",
        pattern=re.compile(
            r"subprocess\.[A-Za-z_]+\([^)]*shell\s*=\s*True|\bos\.system\s*\("  # repolens-ignore
        ),
        recommendation="Pass an argument list with shell=False to prevent command injection.",
        is_secret=False,
        code_only=True,
    ),
    _Rule(
        rule_id="SEC103",
        title="Unsafe Deserialization",
        severity="HIGH",
        pattern=re.compile(
            r"\bpickle\.loads?\s*\(|\byaml\.load\s*\((?![^)]*SafeLoader)"  # repolens-ignore
        ),
        recommendation="Use JSON or yaml.safe_load() instead of untrusted deserialization.",
        is_secret=False,
        code_only=True,
    ),
    _Rule(
        rule_id="SEC104",
        title="Potential XSS Sink",
        severity="MEDIUM",
        pattern=re.compile(
            r"\bdangerouslySetInnerHTML\b|\.innerHTML\s*="  # repolens-ignore
        ),
        recommendation="Prefer textContent or sanitize HTML with a trusted sanitizer library.",
        is_secret=False,
        code_only=True,
    ),
    _Rule(
        rule_id="SEC105",
        title="SQL String Interpolation",
        severity="HIGH",
        pattern=re.compile(
            r"""\.(?:execute|query)\s*\(\s*f["']"""  # repolens-ignore
            r"""\s*(?:SELECT|INSERT|UPDATE|DELETE)\b"""
        ),
        recommendation="Use parameterized queries or prepared statements instead of f-strings.",
        is_secret=False,
        code_only=True,
    ),
    _Rule(
        rule_id="SEC106",
        title="TLS Verification Disabled",
        severity="MEDIUM",
        pattern=re.compile(
            r"\bverify\s*=\s*False\b|\brejectUnauthorized\s*:\s*false\b"  # repolens-ignore
            r"|\bInsecureSkipVerify\s*:\s*true\b"  # repolens-ignore
        ),
        recommendation="Keep TLS certificate verification enabled in production connections.",
        is_secret=False,
        code_only=True,
    ),
    _Rule(
        rule_id="SEC107",
        title="Weak Cryptographic Hash",
        severity="MEDIUM",
        pattern=re.compile(
            r"\bhashlib\.(?:md5|sha1)\s*\("  # repolens-ignore
            r"|\bcreateHash\(\s*[\"'](?:md5|sha1)[\"']"  # repolens-ignore
        ),
        recommendation="Use SHA-256, SHA-3, or a password KDF (scrypt/argon2) instead.",
        is_secret=False,
        code_only=True,
    ),
)

_SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


def shannon_entropy(value: str) -> float:
    """Compute Shannon entropy in bits per character."""
    if not value:
        return 0.0
    counts: dict[str, int] = {}
    for ch in value:
        counts[ch] = counts.get(ch, 0) + 1
    length = len(value)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def _is_placeholder(value: str) -> bool:
    lower = value.lower()
    return any(marker in lower for marker in _PLACEHOLDER_MARKERS)


def redact_value(value: str) -> str:
    """Redact a matched secret value while preserving minimal prefix/suffix context."""
    if len(value) <= 6:
        return "***"
    if len(value) <= 10:
        return f"{value[:2]}***{value[-2:]}"
    return f"{value[:4]}***{value[-3:]}"


def redact_snippet(line: str, match: re.Match[str], group: int = 0) -> str:
    """Return a trimmed snippet with the matched secret span safely redacted."""
    start, end = match.span(group)
    secret = match.group(group)
    redacted = line[:start] + redact_value(secret) + line[end:]
    trimmed = redacted.strip()
    if len(trimmed) > 120:
        return f"{trimmed[:117]}..."
    return trimmed


def _clean_snippet(line: str) -> str:
    trimmed = line.strip()
    if len(trimmed) > 120:
        return f"{trimmed[:117]}..."
    return trimmed


def scan_file_security(content: str, rel_path: str, language: str) -> tuple[SecurityFinding, ...]:
    """Scan a single file for secrets and dangerous code sinks."""
    findings: list[SecurityFinding] = []
    is_doc = language in _DOC_LANGUAGES

    for lineno, line in enumerate(content.splitlines(), start=1):
        if _IGNORE_MARKER in line:
            continue

        matched_secret_on_line = False
        for rule in _RULES:
            if rule.code_only and is_doc:
                continue
            match = rule.pattern.search(line)
            if match is None:
                continue

            if rule.rule_id in ("SEC005", "SEC007"):
                candidate = match.group(1)
                if _is_placeholder(candidate):
                    continue

            if rule.is_secret:
                snippet = redact_snippet(line, match, rule.secret_group)
                matched_secret_on_line = True
            else:
                snippet = _clean_snippet(line)

            findings.append(
                SecurityFinding(
                    rule_id=rule.rule_id,
                    title=rule.title,
                    severity=rule.severity,
                    file_path=rel_path,
                    line=lineno,
                    snippet=snippet,
                    recommendation=rule.recommendation,
                )
            )

        if not matched_secret_on_line and not is_doc:
            ent_match = _ASSIGNMENT_VALUE_RE.search(line)
            if ent_match is not None:
                candidate = ent_match.group(1)
                if not _is_placeholder(candidate) and shannon_entropy(candidate) >= 4.2:
                    findings.append(
                        SecurityFinding(
                            rule_id="SEC006",
                            title="High-Entropy Secret Assignment",
                            severity="MEDIUM",
                            file_path=rel_path,
                            line=lineno,
                            snippet=redact_snippet(line, ent_match, 1),
                            recommendation=(
                                "Verify whether this high-entropy literal is a credential "
                                "and move it to secure configuration if so."
                            ),
                        )
                    )

    findings.sort(key=lambda f: (_SEVERITY_ORDER.get(f.severity, 9), f.file_path, f.line))
    return tuple(findings)


def get_rule_catalog() -> dict[str, tuple[str, str]]:
    """Return mapping of rule_id -> (title, severity) for SARIF driver metadata."""
    catalog = {rule.rule_id: (rule.title, rule.severity) for rule in _RULES}
    catalog["SEC006"] = ("High-Entropy Secret Assignment", "MEDIUM")
    return catalog
