from __future__ import annotations

from pathlib import Path

from mate.memory.store import MemoryStore


def test_owner_profile_seed_is_local_and_idempotent(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "mate.db")

    store.seed_owner_profile()
    first = store.recent_facts(limit=10)
    store.seed_owner_profile()
    second = store.recent_facts(limit=10)

    assert len(first) == 2
    assert second == first
    assert {fact["category"] for fact in first} == {"project", "preference"}
    assert all("MATE" in fact["fact"] for fact in first)
