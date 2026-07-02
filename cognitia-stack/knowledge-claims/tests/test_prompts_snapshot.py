"""Pin the academic system prompts by SHA-256.

These strings are validated content lifted verbatim from the original app. If any
of these tests fail, a prompt changed — make sure it was intentional, then update
the pinned digest below deliberately.
"""

from __future__ import annotations

import hashlib

from app.domain import hierarchy, prompts


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_aristoteles_prompt_unchanged():
    assert _sha256(prompts.ARISTOTELOS_SYSTEM_PROMPT) == (
        "a51b45bbba13c553850d75e9868e3bbe1ac878704765ac3d6c3cc5d515eaf853"
    )


def test_denyer_prompt_unchanged():
    assert _sha256(prompts.DENYER_CIMO_SYSTEM_PROMPT) == (
        "380dcaffadff50f70b0a96f65c122a5e41272b5f40082e36d15f36af00d137f9"
    )


def test_extract_concepts_prompt_unchanged():
    assert _sha256(prompts.EXTRACT_CONCEPTS_SYSTEM_PROMPT) == (
        "6ddcd2faf6e5ad2a400b2dfeee1c923dadc00dfd0da30908171d4d071f92d1d9"
    )


def test_hierarchy_table_unchanged():
    assert _sha256(hierarchy.HIERARCHY_LEVELS_AND_INDICATORS) == (
        "d17251c693e0a69c52fb1d2387581c350dc2453ee08ff51cf06ce08510fd6c51"
    )


def test_toulmin_prompt_with_default_hierarchy_unchanged():
    assert _sha256(prompts._build_toulmin_system_prompt(None)) == (
        "9e9ea4e6c556427b3d5b174f1aa8b3e8b093b4649d4aae5f2743ed110bb8f9f6"
    )


def test_hierarchy_has_ten_levels():
    assert len(hierarchy.HIERARCHY_LEVELS) == 10
    assert hierarchy.HIERARCHY_LEVELS[0]["niveau"] == "Common sense"
    assert hierarchy.HIERARCHY_LEVELS[-1]["niveau"] == "Theory"
