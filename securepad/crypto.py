"""Crypto core for SecurePad: Argon2id key derivation + AES-256-GCM.

No UI code lives here. All primitives come from the `cryptography` package.

File layout (all integers big-endian):

    offset  size  field
    0       4     magic  b"SPAD"
    4       1     format version (1)
    5       1     KDF id (1 = Argon2id)
    6       4     Argon2 time cost (iterations)
    10      4     Argon2 memory cost in KiB
    14      4     Argon2 parallelism (lanes)
    18      1     salt length (16)
    19      16    salt
    35      1     nonce length (12)
    36      12    nonce
    48      2     title length in bytes (UTF-8)
    50      n     title (UTF-8, plaintext)
    50+n    ...   AES-256-GCM ciphertext || 16-byte tag

Everything before the ciphertext is passed to AES-GCM as associated data,
so changing any header byte (title, KDF params, salt, nonce) makes
decryption fail exactly like a wrong password does.
"""

from __future__ import annotations

import hmac
import os
import struct
import unicodedata
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

MAGIC = b"SPAD"
FORMAT_VERSION = 1
KDF_ARGON2ID = 1
SALT_LEN = 16
NONCE_LEN = 12
KEY_LEN = 32  # AES-256
MAX_TITLE_BYTES = 1024

# Fixed part of the header: magic, version, kdf id, t, m, p.
_FIXED = struct.Struct(">4sBBIII")

# Limits applied when *reading* a file, so a malicious file cannot make us
# allocate huge amounts of memory or spin for minutes during key derivation.
_MAX_TIME_COST = 20
_MAX_MEMORY_KIB = 1024 * 1024  # 1 GiB
_MAX_PARALLELISM = 16


class DecryptionError(Exception):
    """Wrong password, or the file was corrupted / tampered with."""


class FormatError(DecryptionError):
    """The file is not a SecurePad note, or uses an unsupported format."""


@dataclass(frozen=True)
class KdfParams:
    time_cost: int = 3
    memory_kib: int = 64 * 1024  # 64 MiB (RFC 9106 "second recommended" option)
    parallelism: int = 4

    def validate(self) -> None:
        if not (1 <= self.time_cost <= _MAX_TIME_COST):
            raise FormatError("Unsupported KDF time cost")
        if not (8 * self.parallelism <= self.memory_kib <= _MAX_MEMORY_KIB):
            raise FormatError("Unsupported KDF memory cost")
        if not (1 <= self.parallelism <= _MAX_PARALLELISM):
            raise FormatError("Unsupported KDF parallelism")


DEFAULT_PARAMS = KdfParams()


@dataclass
class NoteKey:
    """A derived key plus the salt/params it came from.

    Kept in memory while a note is open so it can be re-saved without asking
    for the password again. Drop all references to it when the note closes.
    """

    key: bytes
    salt: bytes
    params: KdfParams

    def matches_password(self, password: str) -> bool:
        """Constant-time check that `password` derives this same key."""
        other = derive_key(password, salt=self.salt, params=self.params)
        return hmac.compare_digest(self.key, other.key)


@dataclass
class Header:
    params: KdfParams
    salt: bytes
    nonce: bytes
    title: str
    raw: bytes  # exact header bytes, used as AEAD associated data


def _normalize_password(password: str) -> bytes:
    # NFC so the same visible password gives the same bytes on every OS/IME.
    return unicodedata.normalize("NFC", password).encode("utf-8")


def derive_key(
    password: str,
    salt: bytes | None = None,
    params: KdfParams = DEFAULT_PARAMS,
) -> NoteKey:
    """Derive a 256-bit key with Argon2id. A new random salt is made if none is given."""
    if not password:
        raise ValueError("Password must not be empty")
    params.validate()
    if salt is None:
        salt = os.urandom(SALT_LEN)
    kdf = Argon2id(
        salt=salt,
        length=KEY_LEN,
        iterations=params.time_cost,
        lanes=params.parallelism,
        memory_cost=params.memory_kib,
    )
    return NoteKey(key=kdf.derive(_normalize_password(password)), salt=salt, params=params)


def _build_header(title: str, key: NoteKey, nonce: bytes) -> bytes:
    title_b = title.encode("utf-8")
    if len(title_b) > MAX_TITLE_BYTES:
        raise ValueError(f"Title is too long (max {MAX_TITLE_BYTES} bytes)")
    p = key.params
    return b"".join(
        [
            _FIXED.pack(MAGIC, FORMAT_VERSION, KDF_ARGON2ID, p.time_cost, p.memory_kib, p.parallelism),
            bytes([len(key.salt)]),
            key.salt,
            bytes([len(nonce)]),
            nonce,
            struct.pack(">H", len(title_b)),
            title_b,
        ]
    )


def parse_header(blob: bytes) -> tuple[Header, bytes]:
    """Split a note file into its header and ciphertext. Does not need the password."""
    try:
        magic, version, kdf_id, t, m, p = _FIXED.unpack_from(blob, 0)
        if magic != MAGIC:
            raise FormatError("Not a SecurePad note")
        if version != FORMAT_VERSION:
            raise FormatError(f"Unsupported note format version {version}")
        if kdf_id != KDF_ARGON2ID:
            raise FormatError("Unsupported key-derivation function")
        params = KdfParams(t, m, p)
        params.validate()

        pos = _FIXED.size
        salt_len = blob[pos]
        pos += 1
        if salt_len != SALT_LEN:
            raise FormatError("Bad salt length")
        salt = blob[pos : pos + salt_len]
        pos += salt_len

        nonce_len = blob[pos]
        pos += 1
        if nonce_len != NONCE_LEN:
            raise FormatError("Bad nonce length")
        nonce = blob[pos : pos + nonce_len]
        pos += nonce_len

        (title_len,) = struct.unpack_from(">H", blob, pos)
        pos += 2
        if title_len > MAX_TITLE_BYTES:
            raise FormatError("Title too long")
        title_b = blob[pos : pos + title_len]
        pos += title_len
        if len(salt) != SALT_LEN or len(nonce) != NONCE_LEN or len(title_b) != title_len:
            raise FormatError("File is truncated")
        title = title_b.decode("utf-8")
    except (struct.error, IndexError, UnicodeDecodeError) as exc:
        raise FormatError("File is truncated or corrupted") from exc

    ciphertext = blob[pos:]
    if len(ciphertext) < 16:  # GCM tag alone is 16 bytes
        raise FormatError("File is truncated")
    return Header(params, salt, nonce, title, blob[:pos]), ciphertext


def read_title(blob: bytes) -> str:
    """Return the plaintext title without decrypting (titles are not secret)."""
    header, _ = parse_header(blob)
    return header.title


def encrypt_note(title: str, plaintext: str, key: NoteKey) -> bytes:
    """Encrypt a note. A fresh random nonce is generated on every call."""
    nonce = os.urandom(NONCE_LEN)
    header = _build_header(title, key, nonce)
    ciphertext = AESGCM(key.key).encrypt(nonce, plaintext.encode("utf-8"), header)
    return header + ciphertext


def decrypt_with_key(blob: bytes, key: NoteKey) -> tuple[str, str]:
    header, ciphertext = parse_header(blob)
    try:
        plaintext = AESGCM(key.key).decrypt(header.nonce, ciphertext, header.raw)
    except InvalidTag:
        raise DecryptionError("Wrong password, or the note file is corrupted or was tampered with.") from None
    return header.title, plaintext.decode("utf-8")


def decrypt_note(blob: bytes, password: str) -> tuple[str, str, NoteKey]:
    """Decrypt a note with its password.

    Returns (title, plaintext, key). Raises DecryptionError on a wrong password
    or any tampering; no partial plaintext is ever returned, because AES-GCM
    checks the tag before releasing any data.
    """
    header, _ = parse_header(blob)
    key = derive_key(password, salt=header.salt, params=header.params)
    title, text = decrypt_with_key(blob, key)
    return title, text, key


def change_password(blob: bytes, old_password: str, new_password: str) -> bytes:
    """Re-encrypt a note under a new password (new salt, new key, new nonce)."""
    title, text, _ = decrypt_note(blob, old_password)
    return encrypt_note(title, text, derive_key(new_password))
