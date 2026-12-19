"""Forecast sheet: the bytes a miner seals on chain for one round.

A miner answers a whole round with one drand-timelocked commitment
(``Commitments.set_commitment`` signed by the hotkey). The plaintext is a
sheet:

    offset  size  field
    0       2     magic  b"TT"
    2       1     version (1)
    3       4     round index, u32 little endian
    7       32    the miner's hotkey public key
    39      2     question count n, u16 little endian
    41      n     one byte per question, in the round's question order:
                  0        abstain (scored as the reference forecast)
                  1..199   probability = value / 200  (0.5% .. 99.5%)

The hotkey is inside the plaintext because a timelock ciphertext is not bound
to its sender: without it, a miner could replay another miner's ciphertext
from chain state and own an identical sheet without being able to read it. A
sheet whose embedded key differs from the committing hotkey is void.

The chain accepts roughly 500 plaintext bytes per commitment, which bounds a
round at :data:`MAX_QUESTIONS`.
"""

from __future__ import annotations

from dataclasses import dataclass

MAGIC = b"TT"
VERSION = 1
HEADER_BYTES = 41
STEP_BP = 50
ABSTAIN = 0
MIN_VALUE = 1
MAX_VALUE = 199
# 41 header bytes + 440 answers = 481 bytes, inside the ~500 byte commitment limit
# measured on testnet (500 accepted, 1000 rejected).
MAX_QUESTIONS = 440


class SheetError(ValueError):
    """The bytes are not a valid sheet for this round and hotkey."""


@dataclass(frozen=True)
class Sheet:
    round_index: int
    hotkey_public_key: bytes
    values: tuple[int, ...]  # one byte per question, 0 = abstain

    def answers_bp(self, question_ids: list[str]) -> dict[str, int]:
        """``{question_id: probability_bp}`` for the answered questions."""
        if len(question_ids) != len(self.values):
            raise SheetError(
                f"sheet has {len(self.values)} answers, round has {len(question_ids)} questions"
            )
        return {
            question_id: value * STEP_BP
            for question_id, value in zip(question_ids, self.values)
            if value != ABSTAIN
        }


def value_from_bp(probability_bp: int) -> int:
    """Nearest sheet value for a probability in basis points, clamped to 0.5%..99.5%."""
    value = (int(probability_bp) + STEP_BP // 2) // STEP_BP
    return min(MAX_VALUE, max(MIN_VALUE, value))


def encode(round_index: int, hotkey_public_key: bytes, values: list[int]) -> bytes:
    if not 0 <= round_index < 2**32:
        raise SheetError("round index out of range")
    if len(hotkey_public_key) != 32:
        raise SheetError("hotkey public key must be 32 bytes")
    if not 0 < len(values) <= MAX_QUESTIONS:
        raise SheetError(f"a sheet carries 1..{MAX_QUESTIONS} answers")
    if any(not (value == ABSTAIN or MIN_VALUE <= value <= MAX_VALUE) for value in values):
        raise SheetError("answers must be 0 (abstain) or 1..199")
    return (
        MAGIC
        + bytes([VERSION])
        + round_index.to_bytes(4, "little")
        + bytes(hotkey_public_key)
        + len(values).to_bytes(2, "little")
        + bytes(values)
    )


def decode(
    payload: bytes,
    *,
    round_index: int | None = None,
    hotkey_public_key: bytes | None = None,
    questions: int | None = None,
) -> Sheet:
    """Parse and validate. The keyword arguments pin what the validator expects."""
    if len(payload) < HEADER_BYTES or payload[:2] != MAGIC:
        raise SheetError("not a TaoTell sheet")
    if payload[2] != VERSION:
        raise SheetError(f"unsupported sheet version {payload[2]}")
    found_round = int.from_bytes(payload[3:7], "little")
    found_key = bytes(payload[7:39])
    count = int.from_bytes(payload[39:41], "little")
    body = payload[HEADER_BYTES:]
    if count != len(body) or not 0 < count <= MAX_QUESTIONS:
        raise SheetError("answer count does not match the sheet length")
    if any(not (value == ABSTAIN or MIN_VALUE <= value <= MAX_VALUE) for value in body):
        raise SheetError("answers must be 0 (abstain) or 1..199")
    if round_index is not None and found_round != round_index:
        raise SheetError(f"sheet is for round {found_round}, expected {round_index}")
    if hotkey_public_key is not None and found_key != bytes(hotkey_public_key):
        raise SheetError("sheet was sealed for a different hotkey")
    if questions is not None and count != questions:
        raise SheetError(f"sheet has {count} answers, round has {questions} questions")
    return Sheet(round_index=found_round, hotkey_public_key=found_key, values=tuple(body))
