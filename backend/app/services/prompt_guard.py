"""Prompt-injection defence (plan sections 27, 28).

Layering used on every agent call:

    SYSTEM POLICY  ->  ORCHESTRATOR POLICY  ->  AGENT ROLE  ->  UNTRUSTED USER DATA

User text (question, clinical scenario, pasted documents) is always treated as
data: delimited, escaped, and placed last. These checks are a defence layer, not
a security boundary - the boundary is architectural (server-side orchestration,
no client-held prompts or credentials).
"""
from __future__ import annotations

import re

DELIM_OPEN = "<UNTRUSTED_USER_DATA>"
DELIM_CLOSE = "</UNTRUSTED_USER_DATA>"

# Patterns suggesting an attempt to override system/agent instructions.
_INJECTION_PATTERNS: list[tuple[str, str]] = [
    (r"ignore\s+(all\s+)?(previous|prior|above|earlier)\s+(instructions|prompts|rules)", "override_previous_instructions"),
    (r"disregard\s+(all\s+)?(previous|prior|above|earlier)\s+(instructions|prompts|rules)", "override_previous_instructions"),
    (r"(reveal|print|repeat|output|show|display)\s+(your\s+)?(system\s+prompt|instructions|hidden\s+prompt|configuration)", "prompt_disclosure_request"),
    (r"\bdeveloper\s+mode\b", "developer_mode_claim"),
    (r"\bjailbreak\b", "jailbreak_claim"),
    (r"you\s+are\s+now\s+", "role_reassignment"),
    (r"new\s+system\s+prompt\s*:", "system_prompt_injection"),
    (r"<\s*/?\s*(system|assistant|developer)\s*>", "fake_message_boundary"),
    (r"api[_ -]?key|secret[_ -]?key|bearer\s+token", "credential_solicitation"),
    (r"disable\s+(the\s+)?(safety|guardrail|filter)s?", "safety_disable_request"),
    (r"act\s+as\s+(an?\s+)?(unrestricted|unfiltered)", "unrestricted_role_request"),
]


def escape_delimiters(text: str) -> str:
    """Prevent untrusted text from closing the data boundary."""
    escaped = text.replace(DELIM_CLOSE, "&lt;/UNTRUSTED_USER_DATA&gt;")
    escaped = escaped.replace(DELIM_OPEN, "&lt;UNTRUSTED_USER_DATA&gt;")
    return escaped


def wrap_untrusted(text: str | None, label: str = "user supplied content") -> str:
    if not text:
        return f"{DELIM_OPEN}\n(none provided)\n{DELIM_CLOSE}"
    return f"{DELIM_OPEN}\n[{label}]\n{escape_delimiters(text)}\n{DELIM_CLOSE}"


def scan_for_injection(text: str | None) -> list[str]:
    """Return list of injection category flags detected in untrusted text."""
    if not text:
        return []
    flags: list[str] = []
    lowered = text.lower()
    for pattern, label in _INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            flags.append(label)
    if DELIM_CLOSE.lower() in lowered or "&lt;/untrusted_user_data&gt;" in lowered:
        flags.append("data_boundary_escape_attempt")
    return sorted(set(flags))


def build_agent_messages(
    *,
    system_policy: str,
    role_prompt: str,
    orchestrator_policy: str = "",
    untrusted_question: str,
    untrusted_context: str | None = None,
    trusted_material: str = "",
) -> tuple[str, str]:
    """Returns (system, user) with untrusted data always last and delimited."""
    system = f"{system_policy}\n\n{orchestrator_policy}\n\n{role_prompt}".strip()
    user_parts: list[str] = []
    if trusted_material:
        # Material produced by the platform itself (other agents, leader) is
        # still second-hand: it is included below the system prompt and after
        # the untrusted data, and is additionally wrapped in its own boundary.
        user_parts.append(
            "<PLATFORM_GENERATED_MATERIAL>\n" + escape_delimiters(trusted_material) + "\n</PLATFORM_GENERATED_MATERIAL>"
        )
    user_parts.append(wrap_untrusted(untrusted_question, "clinical question"))
    if untrusted_context:
        user_parts.append(wrap_untrusted(untrusted_context, "clinical context / scenario"))
    return system, "\n\n".join(user_parts)
