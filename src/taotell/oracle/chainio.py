"""Chain I/O for sealed sheets: the only channel between miners and validators.

A miner seals its sheet with ``Commitments.set_commitment`` (hotkey-signed,
drand-timelocked). A validator never receives anything from a miner: it reads
the sealed commitments that exist in chain state at the round's close block and
opens them with the public drand signature for the round. Because both inputs
are public and pinned, every validator opens the same set of sheets.

Admission rule for round ``k`` with close block ``B`` and drand round ``R``:

    a sheet is admitted iff a ``TimelockEncrypted`` commitment by a registered
    hotkey is present in the state of block ``B`` with ``reveal_round == R``.

``R`` is a fixed delay after the close time (see ``rounds.py``), so at block
``B`` the commitment is still sealed: nobody can read a sheet before the last
moment anyone can submit one, and a commitment made after ``B`` is not in the
state of ``B``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from taotell.oracle import sheet as sheet_format

DRAND_SUFFIX_BYTES = 8


@dataclass(frozen=True)
class Sealed:
    """One timelocked commitment as found in chain state."""

    hotkey: str
    commit_block: int
    reveal_round: int
    ciphertext: bytes  # the inner TLE ciphertext exactly as stored on chain


_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def public_key_of(ss58_address: str) -> bytes:
    """The 32-byte public key inside an SS58 address (checksum verified)."""
    import hashlib

    number = 0
    for char in ss58_address:
        number = number * 58 + _B58.index(char)
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big")
    raw = b"\x00" * (len(ss58_address) - len(ss58_address.lstrip("1"))) + raw
    prefix = 1 if raw[0] < 64 else 2
    if len(raw) != prefix + 32 + 2:
        raise ValueError(f"not a 32-byte SS58 address: {ss58_address}")
    body, checksum = raw[:-2], raw[-2:]
    if hashlib.blake2b(b"SS58PRE" + body, digest_size=64).digest()[:2] != checksum:
        raise ValueError(f"bad SS58 checksum: {ss58_address}")
    return body[prefix:]


def _compact_length(length: int) -> bytes:
    """SCALE compact encoding of a vector length."""
    if length < 1 << 6:
        return bytes([length << 2])
    if length < 1 << 14:
        return ((length << 2) | 1).to_bytes(2, "little")
    if length < 1 << 30:
        return ((length << 2) | 2).to_bytes(4, "little")
    raise ValueError("ciphertext too long")


def portable_envelope(ciphertext: bytes, reveal_round: int) -> bytes:
    """``SCALE(Vec<u8>(inner)) || u64_le(round)``: the decryptor's envelope
    rebuilt from a bare inner ciphertext and its round."""
    return (
        _compact_length(len(ciphertext))
        + bytes(ciphertext)
        + int(reveal_round).to_bytes(DRAND_SUFFIX_BYTES, "little")
    )


def open_sealed(ciphertext: bytes, reveal_round: int, drand_signature_hex: str) -> bytes:
    """Decrypt one sealed commitment with the drand signature of its round.

    Pure local cryptography: given the signature, no network is involved, so a
    stored evidence bundle re-opens offline.

    The bittensor SDK stores its whole envelope in the ``encrypted`` field
    (measured on testnet: 254 bytes longer than the plaintext, ending in the
    round), so the stored bytes open as they are. A client that stores only the
    inner ciphertext is handled by rebuilding the envelope. AES-GCM
    authenticates the plaintext, so at most one of the two can succeed.
    """
    import bittensor_core as core

    try:
        return bytes(core.decrypt_with_signature(bytes(ciphertext), drand_signature_hex))
    except Exception:  # noqa: BLE001 - the decryptor raises plain ValueError
        return bytes(
            core.decrypt_with_signature(
                portable_envelope(ciphertext, reveal_round), drand_signature_hex
            )
        )


def drand_signature(reveal_round: int) -> str:
    """Hex BLS signature of a published drand quicknet round."""
    import bittensor_core as core

    return str(core.get_signature_for_round(int(reveal_round)))


def _hex_bytes(value: Any) -> bytes:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    text = str(value)
    return bytes.fromhex(text.removeprefix("0x"))


def sealed_from_rows(rows: dict[str, Any]) -> dict[str, Sealed]:
    """Extract sealed commitments from ``client.subnets.commitments(...)`` rows."""
    sealed: dict[str, Sealed] = {}
    for hotkey, row in rows.items():
        fields = getattr(row, "fields", None) or []
        for item in fields:
            inner = item.get("TimelockEncrypted") if isinstance(item, dict) else None
            if not inner:
                continue
            sealed[hotkey] = Sealed(
                hotkey=hotkey,
                commit_block=int(getattr(row, "block", 0) or 0),
                reveal_round=int(inner["reveal_round"]),
                ciphertext=_hex_bytes(inner["encrypted"]),
            )
            break
    return sealed


async def sealed_at(client: Any, netuid: int, block: int) -> dict[str, Sealed]:
    """Every sealed commitment in the state of ``block`` on ``netuid``."""
    rows = await client.subnets.commitments(int(netuid), block=int(block))
    return sealed_from_rows(rows)


def admit(
    sealed: dict[str, Sealed],
    *,
    reveal_round: int,
    round_index: int,
    questions: int,
    drand_signature_hex: str,
    public_keys: dict[str, bytes],
) -> tuple[dict[str, sheet_format.Sheet], dict[str, str]]:
    """Open and validate the sheets of one round.

    ``public_keys[hotkey]`` are the registered hotkeys' 32-byte public keys at
    the close block. Returns ``(sheets, rejected)`` where ``rejected`` maps a
    hotkey to the reason its commitment was not admitted.
    """
    sheets: dict[str, sheet_format.Sheet] = {}
    rejected: dict[str, str] = {}
    for hotkey in sorted(sealed):
        entry = sealed[hotkey]
        if entry.reveal_round != reveal_round:
            continue  # a commitment for another round or another purpose
        if hotkey not in public_keys:
            rejected[hotkey] = "hotkey is not registered on the subnet"
            continue
        try:
            payload = open_sealed(entry.ciphertext, entry.reveal_round, drand_signature_hex)
        except Exception as error:  # noqa: BLE001 - the decryptor raises plain ValueError
            rejected[hotkey] = f"ciphertext does not open: {error}"
            continue
        try:
            sheets[hotkey] = sheet_format.decode(
                payload,
                round_index=round_index,
                hotkey_public_key=public_keys[hotkey],
                questions=questions,
            )
        except sheet_format.SheetError as error:
            rejected[hotkey] = str(error)
    return sheets, rejected


async def sealed_from_head(client: Any, netuid: int) -> dict[str, Sealed]:
    """Every sealed commitment in the current head state."""
    rows = await client.subnets.commitments(int(netuid))
    return sealed_from_rows(rows)


async def seal_raw(
    client: Any,
    wallet: Any,
    netuid: int,
    ciphertext: bytes,
    reveal_round: int,
) -> Any:
    """Submit an already encrypted commitment. Signed by the hotkey; the owning
    coldkey pays the fee."""
    from dataclasses import dataclass as _dataclass

    from bittensor._generated import calls
    from bittensor.intents.base import BuiltCall, Intent

    @_dataclass
    class SealSheet(Intent):
        op = "taotell_seal_sheet"
        signer = "hotkey"
        netuid: int = 0
        ciphertext: bytes = b""
        reveal_round: int = 0

        async def build(self, substrate: Any, wallet: Any) -> Any:
            info = {
                "fields": [
                    {
                        "TimelockEncrypted": {
                            "encrypted": bytes(self.ciphertext),
                            "reveal_round": int(self.reveal_round),
                        }
                    }
                ]
            }
            call = await substrate.compose(
                calls.Call("Commitments", "set_commitment", {"netuid": self.netuid, "info": info})
            )
            return BuiltCall(call, {"reveal_round": int(self.reveal_round)})

        def summary(self) -> str:
            return f"seal a forecast sheet on netuid {self.netuid} until drand round {self.reveal_round}"

    return await client.execute(
        SealSheet(netuid=int(netuid), ciphertext=bytes(ciphertext), reveal_round=int(reveal_round)),
        wallet,
    )


def encrypt(payload: bytes, reveal_round: int) -> bytes:
    """Timelock-encrypt a sheet to a drand round (local cryptography)."""
    import bittensor_core as core

    ciphertext, actual = core.encrypt_at_round(bytes(payload), int(reveal_round))
    if int(actual) != int(reveal_round):
        raise ValueError(f"encrypted to round {actual}, wanted {reveal_round}")
    return bytes(ciphertext)


async def seal(
    client: Any,
    wallet: Any,
    netuid: int,
    payload: bytes,
    reveal_round: int,
) -> Any:
    """Encrypt a sheet to the round's drand round and submit it."""
    return await seal_raw(client, wallet, netuid, encrypt(payload, reveal_round), reveal_round)
