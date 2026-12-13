"""Deduplication and title-relevance filtering for job postings."""

from __future__ import annotations

import re
from typing import Any

_STOPWORDS = {
    "a",
    "an",
    "and",
    "at",
    "for",
    "in",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
    "senior",
    "junior",
    "lead",
    "staff",
    "principal",
    "associate",
    "intern",
    "i",
    "ii",
    "iii",
}


def _norm_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def _meaningful_tokens(text: str) -> set[str]:
    return {
        tok
        for tok in _norm_text(text).split()
        if len(tok) >= 2 and tok not in _STOPWORDS
    }


def is_relevant_title(
    title: str,
    requested_role: str,
    planned_titles: list[str] | None = None,
) -> bool:
    """Return True if posting title shares meaningful domain tokens with the target role."""
    title_tokens = _meaningful_tokens(title)
    if not title_tokens:
        return False

    target_phrases = [requested_role, *(planned_titles or [])]
    target_tokens: set[str] = set()
    for phrase in target_phrases:
        target_tokens.update(_meaningful_tokens(phrase))

    if not target_tokens:
        return True

    return bool(title_tokens & target_tokens)


def clean_and_dedupe_postings(
    raw_postings: list[dict[str, Any]],
    requested_role: str,
    planned_titles: list[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Dedupe by ID then normalized (title, company, location), and filter irrelevant titles."""
    seen_ids: set[str] = set()
    seen_signatures: set[tuple[str, str, str]] = set()
    cleaned: list[dict[str, Any]] = []

    dupes_removed = 0
    irrelevant_removed = 0

    for posting in raw_postings:
        pid = str(posting.get("id") or "").strip()
        if pid and pid in seen_ids:
            dupes_removed += 1
            continue

        title = str(posting.get("title") or "").strip()
        company = str(posting.get("company") or "").strip()
        location = str(posting.get("location") or "").strip()
        sig = (_norm_text(title), _norm_text(company), _norm_text(location))

        if sig in seen_signatures:
            dupes_removed += 1
            continue

        if not is_relevant_title(title, requested_role, planned_titles):
            irrelevant_removed += 1
            continue

        if pid:
            seen_ids.add(pid)
        seen_signatures.add(sig)
        cleaned.append(posting)

    metrics = {
        "raw_count": len(raw_postings),
        "dupes_removed": dupes_removed,
        "irrelevant_removed": irrelevant_removed,
        "cleaned_count": len(cleaned),
    }
    return cleaned, metrics
