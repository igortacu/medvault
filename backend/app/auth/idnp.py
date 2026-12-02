"""The patient's IDNP (Moldovan personal identification number).

Given once at sign-up and fixed afterwards. It is what identifies the patient to a
hospital when an institution is connected, so the backend sends the stored value
and never one typed by the client.

At rest it is kept twice, neither time in clear:

* ``idnp_ciphertext`` (+ ``idnp_key_version``): AES-256-GCM with the metadata
  keyring (app/crypto/metadata.py), decrypted only to send it to an institution.
* ``idnp_hash``: HMAC-SHA256 under a key derived from the keyring, with a UNIQUE
  constraint, so one IDNP can belong to one account only. The encryption uses a
  random nonce, so equal IDNPs never produce equal ciphertexts; the keyed hash is
  what makes the uniqueness check possible without decrypting every row.
"""
import hashlib
import hmac

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.crypto import metadata

IDNP_LENGTH = 13
# Control digit: the first 12 digits weighted 7, 3, 1, 7, 3, 1, ... summed mod 10.
_WEIGHTS = (7, 3, 1) * 4
_HASH_INFO = b"medvault idnp lookup v1"


def checksum_ok(value: str) -> bool:
    if len(value) != IDNP_LENGTH or not value.isascii() or not value.isdigit():
        return False
    total = sum(int(digit) * weight for digit, weight in zip(value, _WEIGHTS))
    return total % 10 == int(value[-1])


def validate_idnp(value: str) -> str:
    """Strip spaces; return the IDNP or raise ValueError with a user-facing message."""
    raw = "".join((value or "").split())
    if len(raw) != IDNP_LENGTH or not raw.isascii() or not raw.isdigit():
        raise ValueError("The IDNP has exactly 13 digits.")
    if not checksum_ok(raw):
        raise ValueError("This is not a valid IDNP. Check the digits.")
    return raw


def _hash_key() -> bytes:
    # Derived from the oldest key in the ring, which rotation keeps forever (old rows
    # must stay decryptable), so the lookup hash never changes under rotation.
    keyring = metadata._get_keyring()
    root = keyring.keys[min(keyring.keys)]
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=None, info=_HASH_INFO
    ).derive(root)


def lookup_hash(idnp: str) -> bytes:
    return hmac.new(_hash_key(), idnp.encode("ascii"), hashlib.sha256).digest()


def encrypt(idnp: str) -> tuple[bytes, int]:
    return metadata.encrypt(idnp)


def decrypt(ciphertext: bytes, key_version: int) -> str:
    return metadata.decrypt(ciphertext, key_version)


def mask(idnp: str) -> str:
    """'2001234567896' -> '200•••••••896': enough for the owner to recognise it."""
    return f"{idnp[:3]}{'•' * (len(idnp) - 6)}{idnp[-3:]}"
