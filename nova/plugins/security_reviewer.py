"""Security reviewer plugin — scan code/text for common vulnerabilities.

Source of the workflow (ideas + behaviour only — no code copied):
    ECC (affaan-m/ECC, MIT License) — `agents/security-reviewer.md`
    and `skills/security-review/SKILL.md`
    (https://github.com/affaan-m/ECC)
    The ECC reviewer's workflow: initial scan for secrets, OWASP Top 10
    check, flag known-dangerous code patterns with severity + fix, note
    common false positives and verify context before flagging, and treat
    a CRITICAL finding as needing immediate attention.

This file is Nova's own original implementation of that workflow: a
deterministic pattern scan over the code/text the user supplies, plus
an OWASP Top 10 checklist. It never claims the scan is exhaustive —
a clean scan means "no known pattern matched", not "this code is
secure". It never writes files, never runs the scanned code, and never
logs or stores secrets it finds (findings show the line and the kind
of secret, never the secret value itself).
"""

from __future__ import annotations

import re

PLUGIN = {
    "name": "security_reviewer",
    "description": (
        "Review code or text for common security issues: hardcoded "
        "secrets, shell/SQL injection patterns, unsafe deserialization, "
        "XSS-prone output, weak hashing, plaintext HTTP, and logging of "
        "secrets. Reports each finding with severity, line number and a "
        "fix. This is a pattern scan, NOT a full audit — it cannot prove "
        "code secure. Actions: review (scan supplied code) or checklist "
        "(OWASP Top 10 review checklist)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "review | checklist",
                "enum": ["review", "checklist"],
            },
            "code": {"type": "STRING",
                     "description": "Code or text to scan, for action=review"},
            "filename": {"type": "STRING",
                         "description": "Optional filename the code came from "
                                        "(helps judge false positives, e.g. "
                                        "test files or .env.example)"},
        },
        "required": ["action"],
    },
    "tier": "extra",
    "brief": "Scan code for common security issues (pattern scan, not a full audit).",
}

# (severity, title, regex, fix) — order is the report order.
_PATTERNS: list[tuple[str, str, str, str]] = [
    ("CRITICAL", "Hardcoded secret (API key / password / token)",
     r"""(?i)\b(api[_-]?key|apikey|secret|password|passwd|auth[_-]?token|access[_-]?token)\b\s*[:=]\s*['"][^'"]{6,}['"]""",
     "Move it to an environment variable or the secure keystore — never "
     "commit a secret in code. If it was ever committed, rotate it."),
    ("CRITICAL", "Shell command built from input",
     r"""(?i)\b(os\.system|os\.popen|commands\.getoutput)\s*\(|subprocess\.\w+\([^)]*shell\s*=\s*True""",
     "Use a safe API with an argument list (e.g. subprocess.run([...]) "
     "with shell=False) and never pass user input to a shell."),
    ("CRITICAL", "String-concatenated SQL query",
     r"""(?i)(['"]\s*SELECT\b[^'"]*['"]\s*\+|f['"]SELECT\b[^'"]*\{|['"]SELECT\b[^'"]*['"]\s*(%|\.format\s*\())""",
     "Use parameterized queries / placeholders — never build SQL from "
     "strings or f-strings with user input."),
    ("CRITICAL", "Plaintext password comparison",
     r"""(?i)if\s+\w*password\w*\s*==\s*['"]|if\s+['"][^'"]+['"]\s*==\s*\w*password\w*""",
     "Store passwords hashed (bcrypt/argon2/scrypt) and compare with the "
     "hashing library's check function, never '=='."),
    ("HIGH", "User input assigned to innerHTML / document.write",
     r"""(?i)\.innerHTML\s*=|document\.write\s*\(|dangerouslySetInnerHTML""",
     "Use textContent or a sanitizer (e.g. DOMPurify) — never put "
     "unescaped user input into HTML."),
    ("HIGH", "Fetch/request to a user-provided URL (SSRF risk)",
     r"""(?i)\b(fetch|requests\.(get|post)|urllib\.request\.urlopen|axios\.(get|post))\s*\(\s*(?!['"]https?://)[a-zA-Z_][\w.]*""",
     "Validate the URL against a whitelist of allowed hosts before "
     "fetching anything the user supplied."),
    ("HIGH", "Unsafe deserialization",
     r"""(?i)\b(pickle\.loads?|yaml\.load\s*\(|marshal\.loads?|eval\s*\(|exec\s*\()""",
     "Never deserialize untrusted input with pickle/marshal/eval/exec. "
     "Use json.loads, or yaml.safe_load for YAML."),
    ("HIGH", "No rate limiting hint on a sensitive route",
     r"""(?i)@app\.(route|post|get)\s*\(['"]/(login|register|reset|payment)""",
     "This is only a hint, not proof — confirm the route has rate "
     "limiting and brute-force protection before shipping."),
    ("MEDIUM", "Weak hash (MD5/SHA1) — fine for checksums, not passwords",
     r"""(?i)\bhashlib\.(md5|sha1)\s*\(|CryptoJS\.MD5|md5\s*\(""",
     "MD5/SHA1 are fine for file checksums. For passwords use "
     "bcrypt/argon2/scrypt; for integrity use SHA-256 or better."),
    ("MEDIUM", "Plaintext HTTP URL (not localhost)",
     r"""(?i)['"]http://(?!localhost|127\.0\.0\.1|192\.168\.|10\.)[^\s'"]+""",
     "Use HTTPS — plaintext HTTP exposes data and credentials on the network."),
    ("MEDIUM", "Possible secret in logs/output",
     r"""(?i)\b(print|log\w*|console\.log)\s*\([^)]*\b(password|api[_-]?key|secret|token)\b""",
     "Never log secrets or credentials — sanitize log output first."),
    ("MEDIUM", "Math.random used where security randomness is needed",
     r"""(?i)\b(Math\.random|random\.random)\s*\(\s*\)""",
     "For tokens/secrets use a cryptographic RNG (secrets module, "
     "crypto.randomBytes) — Math.random/random.random is predictable."),
]

_CHECKLIST = """OWASP Top 10 review checklist (ECC security-reviewer workflow):
1. Injection — queries parameterized? User input sanitized? ORM used safely?
2. Broken Auth — passwords hashed (bcrypt/argon2)? Tokens validated? Sessions secure?
3. Sensitive Data — HTTPS enforced? Secrets in env vars, never in code? Logs sanitized?
4. XXE — XML parsers configured securely? External entities disabled?
5. Broken Access — auth checked on every route? CORS properly configured?
6. Misconfiguration — default creds changed? Debug mode off in prod? Security headers set?
7. XSS — output escaped? CSP set? Framework auto-escaping on?
8. Insecure Deserialization — user input deserialized safely (JSON, never pickle/eval)?
9. Known Vulnerabilities — dependencies up to date? Audit clean?
10. Insufficient Logging — security events logged? Alerts configured?
Run this checklist on every change touching auth, API endpoints, user input, DB queries, file uploads, payments, or external APIs — before it ships."""


def _is_likely_false_positive(filename: str, line: str) -> str | None:
    """Return a reason when a match is probably benign, else None."""
    name = (filename or "").lower()
    if name.endswith(".example") or ".env.example" in name:
        return "example file — placeholder values are expected here"
    if "test" in name.split("/")[-1] or "fixture" in name:
        return "test/fixture file — test credentials are usually fine if clearly marked"
    if "public" in line.lower() and "key" in line.lower():
        return "may be a genuinely public key — verify it is meant to be public"
    return None


def scan(code: str, filename: str = "") -> dict:
    """Deterministic pattern scan. Returns findings + counts + notes.

    Secret values are never included in the output — only the line
    number and the kind of pattern that matched."""
    findings: list[dict] = []
    notes: list[str] = []
    lines = code.splitlines()
    for severity, title, pattern, fix in _PATTERNS:
        try:
            rx = re.compile(pattern)
        except re.error:
            continue
        for i, line in enumerate(lines, 1):
            if not rx.search(line):
                continue
            fp = _is_likely_false_positive(filename, line)
            if fp:
                notes.append(f"Line {i}: possible {title} skipped — {fp}.")
                continue
            # Redact quoted values in the snippet — a finding must never
            # echo a (possible) secret back into the report or the log.
            snippet = re.sub(r"""(['"])[^'"]{4,}\1""", r"\1***\1",
                             line.strip())[:100]
            findings.append({"severity": severity, "line": i,
                             "title": title, "fix": fix,
                             "snippet": snippet})
    order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2}
    findings.sort(key=lambda f: (order[f["severity"]], f["line"]))
    counts = {sev: sum(1 for f in findings if f["severity"] == sev)
              for sev in ("CRITICAL", "HIGH", "MEDIUM")}
    return {"findings": findings, "counts": counts, "notes": notes}


def format_report(code: str, filename: str = "") -> str:
    result = scan(code, filename)
    findings = result["findings"]
    counts = result["counts"]
    lines = ["Security review — pattern scan",
             f"Findings: {len(findings)} total "
             f"({counts['CRITICAL']} CRITICAL, {counts['HIGH']} HIGH, "
             f"{counts['MEDIUM']} MEDIUM)"]
    if not findings:
        lines.append("No known-dangerous pattern matched.")
    for f in findings:
        lines.append("")
        lines.append(f"[{f['severity']}] {f['title']} — line {f['line']}")
        lines.append(f"  Code: {f['snippet']}")
        lines.append(f"  Fix: {f['fix']}")
    for note in result["notes"]:
        lines.append(f"Note: {note}")
    lines.append("")
    lines.append("Honest limit: this is a pattern scan of the text given — "
                 "NOT a full audit and NOT exhaustive. A clean scan does not "
                 "mean the code is secure; issues in logic, auth flow, "
                 "dependencies and configuration need a human review and, "
                 "for anything sensitive, a proper audit before shipping.")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action") or "").strip().lower()
    if action == "checklist":
        return _CHECKLIST
    if action != "review":
        return "Security reviewer ke liye action bataiye: review ya checklist."
    code = str((parameters or {}).get("code") or "")
    if not code.strip():
        return ("Kis code ko review karoon? 'code' mein code/text dein — "
                "jaise ek function ya ek file ka hissa.")
    filename = str((parameters or {}).get("filename") or "").strip()
    result = format_report(code, filename)
    # Optional model second opinion — labelled as such, never replacing
    # the deterministic scan.
    model = (session_memory or {}).get("model")
    if model is not None:
        try:
            opinion = model(
                "You are a security reviewer. Briefly list any security "
                "issue you see in this code (max 5 bullets), or say 'no "
                "issue seen'. Do not repeat the pattern scan; add only "
                "what it may have missed.\n\n" + code[:4000])
        except Exception:
            opinion = None
        if opinion and opinion.strip():
            result += ("\n\nModel second opinion (not a replacement for the "
                       f"scan above):\n{opinion.strip()}")
    if player:
        try:
            player.write_log(f"JARVIS: Security review done.")
        except Exception:
            pass
    return result
