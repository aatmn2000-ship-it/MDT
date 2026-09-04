"""Server-side prompt templates (plan sections 26, 27, 33).

Templates never leave the server. Each template's content hash becomes part of
the prompt version recorded on every agent call, so a stored session can always
answer "which prompt produced this?".
"""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import get_settings

settings = get_settings()

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "agents" / "templates"
SPECIALTY_DIR = Path(__file__).resolve().parent.parent / "agents" / "specialties"

_FOR_BLOCK = re.compile(r"\{%\s*for\s+(\w+)\s+in\s+(\w+)\s*%\}(.*?)\{%\s*endfor\s*%\}", re.DOTALL)
_VAR = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def render(template: str, **variables: Any) -> str:
    """Minimal, dependency-free template renderer ({{ var }} + {% for %} loops)."""

    def expand(match: re.Match[str]) -> str:
        item_name, list_name, body = match.group(1), match.group(2), match.group(3)
        items = variables.get(list_name) or []
        parts = []
        for item in items:
            parts.append(_VAR.sub(lambda m: str(item) if m.group(1) == item_name else _sub(m, variables), body))
        return "".join(parts)

    rendered = _FOR_BLOCK.sub(expand, template)
    return _VAR.sub(lambda m: _sub(m, variables), rendered)


def _sub(match: re.Match[str], variables: dict[str, Any]) -> str:
    value = variables.get(match.group(1), "")
    return "" if value is None else str(value)


class PromptRegistry:
    def __init__(self, template_dir: Path = TEMPLATE_DIR) -> None:
        self.template_dir = template_dir
        self._cache: dict[str, str] = {}

    def load(self, name: str) -> str:
        if name not in self._cache:
            path = self.template_dir / f"{name}.md"
            if not path.exists():
                raise FileNotFoundError(f"Prompt template not found: {path}")
            self._cache[name] = path.read_text(encoding="utf-8")
        return self._cache[name]

    def version(self, name: str) -> str:
        content = self.load(name)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()[:10]

    def versions(self) -> dict[str, str]:
        return {p.stem: self.version(p.stem) for p in sorted(self.template_dir.glob("*.md"))}

    def system_policy(self) -> str:
        return self.load("system_policy")

    def render(self, name: str, **variables: Any) -> str:
        return render(self.load(name), **variables)


@lru_cache
def get_prompt_registry() -> PromptRegistry:
    return PromptRegistry()
