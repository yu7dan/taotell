"""Round schedule: pure integer time arithmetic every participant can redo.

A round is a batch of questions that open, close and reveal together:

    opens_at   = genesis + index * period        questions are fixed from chain state here
    closes_at  = opens_at + commit_window        the last moment a sheet can be sealed
    drand      = first quicknet round at or after closes_at + reveal_delay
    resolves   = closes_at + horizon             one resolution batch per horizon

Three chain anchors pin a round, each the first block whose timestamp is at or
after a schedule time:

    open anchor     (data chain)     state the question thresholds are computed from
    close anchor    (scoring chain)  state whose sealed commitments are admitted
    resolve anchor  (data chain)     state the outcomes are read from

Times are integer Unix seconds. The drand round is computed with the public
quicknet parameters, so a miner needs no validator to know what to seal to.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

# drand quicknet (chain hash 52db9ba7...c84e971): round 1 at genesis, one round every 3 s.
DRAND_GENESIS = 1_692_803_367
DRAND_PERIOD = 3


def drand_round_at(unix_seconds: int) -> int:
    """First quicknet round published at or after ``unix_seconds``."""
    elapsed = int(unix_seconds) - DRAND_GENESIS
    if elapsed <= 0:
        return 1
    return -(-elapsed // DRAND_PERIOD) + 1


def drand_round_time(reveal_round: int) -> int:
    """Unix second at which a quicknet round is published."""
    return DRAND_GENESIS + (int(reveal_round) - 1) * DRAND_PERIOD


def iso(unix_seconds: int) -> str:
    return datetime.fromtimestamp(int(unix_seconds), tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text: str) -> int:
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        raise ValueError(f"timestamp has no timezone: {text}")
    return int(moment.timestamp())


@dataclass(frozen=True)
class Schedule:
    genesis: int  # Unix seconds of round 0's open time
    period: int = 6 * 3600
    commit_window: int = 3600
    # Sheets unlock this long after the close time, so the close anchor block
    # (first block at or after closes_at) still sees them sealed.
    reveal_delay: int = 60
    horizons: tuple[int, ...] = (6 * 3600, 24 * 3600)

    def __post_init__(self) -> None:
        if self.period <= 0 or not 0 < self.commit_window <= self.period:
            raise ValueError("commit window must be within the round period")
        if self.reveal_delay < 2 * 12:
            raise ValueError("reveal delay must cover at least two block times")
        if not self.horizons or any(h <= self.reveal_delay for h in self.horizons):
            raise ValueError("every horizon must outlast the reveal delay")
        if len(set(self.horizons)) != len(self.horizons):
            raise ValueError("horizons must be distinct")

    def opens_at(self, index: int) -> int:
        if index < 0:
            raise ValueError("round index is non-negative")
        return self.genesis + index * self.period

    def closes_at(self, index: int) -> int:
        return self.opens_at(index) + self.commit_window

    def reveal_round(self, index: int) -> int:
        return drand_round_at(self.closes_at(index) + self.reveal_delay)

    def reveals_at(self, index: int) -> int:
        return drand_round_time(self.reveal_round(index))

    def resolves_at(self, index: int, horizon: int) -> int:
        if horizon not in self.horizons:
            raise ValueError(f"unknown horizon {horizon}")
        return self.closes_at(index) + horizon

    def batch_id(self, index: int, horizon: int) -> str:
        """Questions resolved from one pinned block share this id."""
        return iso(self.resolves_at(index, horizon))

    def round_open_at(self, unix_seconds: int) -> int | None:
        """Index of the round whose commit window contains ``unix_seconds``."""
        if unix_seconds < self.genesis:
            return None
        index = (int(unix_seconds) - self.genesis) // self.period
        return index if unix_seconds < self.closes_at(index) else None

    def latest_opened(self, unix_seconds: int) -> int | None:
        """Index of the most recent round opened at or before ``unix_seconds``."""
        if unix_seconds < self.genesis:
            return None
        return (int(unix_seconds) - self.genesis) // self.period

    def phase(self, index: int, unix_seconds: int) -> str:
        if unix_seconds < self.opens_at(index):
            return "scheduled"
        if unix_seconds < self.closes_at(index):
            return "open"
        if unix_seconds < self.reveals_at(index):
            return "sealed"
        if unix_seconds < self.closes_at(index) + max(self.horizons):
            return "revealed"
        return "resolved"
