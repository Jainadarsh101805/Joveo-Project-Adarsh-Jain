"""Skill extraction with editable alias normalization and strict text grounding."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.schemas import SkillStat

DEFAULT_ALIASES_PATH = Path(__file__).resolve().parent / "skill_aliases.json"


def load_skill_aliases(path: Path | None = None) -> dict[str, list[str]]:
    """Load canonical skill -> alias list mapping from JSON."""
    target = path or DEFAULT_ALIASES_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    return {str(k): [str(v) for v in vals] for k, vals in data.items()}


def _compile_alias_patterns(
    aliases_map: dict[str, list[str]],
) -> dict[str, list[re.Pattern[str]]]:
    compiled: dict[str, list[re.Pattern[str]]] = {}
    for canonical, aliases in aliases_map.items():
        patterns: list[re.Pattern[str]] = []
        for alias in aliases:
            escaped = re.escape(alias.lower())
            # Use non-word boundaries so symbols like C++, C#, .NET, CI/CD match safely
            patterns.append(re.compile(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", re.IGNORECASE))
        compiled[canonical] = patterns
    return compiled


def extract_skills_from_text(
    text: str,
    compiled_patterns: dict[str, list[re.Pattern[str]]],
) -> list[str]:
    """Return canonical skills that appear verbatim (via alias) in text."""
    found: list[str] = []
    for canonical, patterns in compiled_patterns.items():
        if any(pat.search(text) for pat in patterns):
            found.append(canonical)
    return found


def aggregate_skills(
    postings: list[dict[str, Any]],
    aliases_path: Path | None = None,
    top_k: int = 12,
) -> tuple[list[SkillStat], int]:
    """Count each canonical skill at most once per posting; return top_k and visible count."""
    aliases_map = load_skill_aliases(aliases_path)
    compiled = _compile_alias_patterns(aliases_map)

    total = len(postings)
    skill_to_ids: dict[str, list[str]] = {}
    postings_with_skills = 0

    for idx, posting in enumerate(postings):
        pid = str(posting.get("id") or f"idx_{idx}")
        text = f"{posting.get('title', '')}\n{posting.get('description', '')}"
        matched = extract_skills_from_text(text, compiled)
        if matched:
            postings_with_skills += 1
        for skill in matched:
            skill_to_ids.setdefault(skill, []).append(pid)

    stats: list[SkillStat] = []
    for skill, ids in skill_to_ids.items():
        count = len(ids)
        share = round((count / total) * 100.0, 1) if total > 0 else 0.0
        stats.append(
            SkillStat(
                name=skill,
                count=count,
                share_pct=share,
                denominator=total,
                posting_ids=ids,
            )
        )

    stats.sort(key=lambda s: (-s.count, s.name.lower()))
    return stats[:top_k], postings_with_skills
