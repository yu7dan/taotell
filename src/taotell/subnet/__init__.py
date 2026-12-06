"""TaoTell subnet core: commit/reveal protocol, validator, miner, chain access.

Public surface (contract v2): records are canonical-JSON signed, scoring is
integer basis points, and chain writes go through bittensor v11 intents.
"""

from .canonical import (
    SCHEMA,
    CanonicalError,
    canonical_json,
    digest,
    parse_utc,
    sha256_hex,
    utc_now,
)
from .protocol import (
    COMMIT_DOMAIN,
    ProtocolError,
    build_commit,
    build_reveal,
    check_windows,
    commit_hash,
    commit_preimage,
    new_nonce,
    new_submission_id,
    seal,
    verify_record,
    verify_reveal,
)
from .scoring import (
    MIN_FINALIZED_QUESTIONS,
    ScoreRow,
    WeightResult,
    aggregate_weights,
    brier_bp,
    decayed_score_bp,
    normalize_bp,
    score_bp,
    to_u16,
)
from .store import RecordStore

__all__ = [
    "COMMIT_DOMAIN",
    "MIN_FINALIZED_QUESTIONS",
    "SCHEMA",
    "CanonicalError",
    "ProtocolError",
    "RecordStore",
    "ScoreRow",
    "WeightResult",
    "aggregate_weights",
    "brier_bp",
    "build_commit",
    "build_reveal",
    "canonical_json",
    "check_windows",
    "commit_hash",
    "commit_preimage",
    "decayed_score_bp",
    "digest",
    "new_nonce",
    "new_submission_id",
    "normalize_bp",
    "parse_utc",
    "score_bp",
    "seal",
    "sha256_hex",
    "to_u16",
    "utc_now",
    "verify_record",
    "verify_reveal",
]
