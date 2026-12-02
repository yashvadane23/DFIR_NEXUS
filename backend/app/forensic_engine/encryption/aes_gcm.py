import base64
import hashlib
import os
import secrets
from pathlib import Path
from typing import Tuple

from argon2.low_level import Type, hash_secret_raw
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC_HEADER = b"DFNXAES1"  # 8 bytes


def derive_key_argon2id(password: str, salt: bytes) -> bytes:
    """Derive a 256-bit (32-byte) AES key from a password using Argon2id."""
    return hash_secret_raw(
        secret=password.encode("utf-8"),
        salt=salt,
        time_cost=3,
        memory_cost=65536,
        parallelism=4,
        hash_len=32,
        type=Type.ID,
    )


def generate_case_key_material(master_password: str) -> Tuple[bytes, str, str, str, str]:
    """
    Create a random 256-bit Data Encryption Key (DEK) for a case, wrap it twice:
    1) Using Argon2id(master_password, salt) -> stored as encryption_verifier
    2) Using a generated one-time recovery key -> returned once to user, hash stored for validation
    Returns: (dek_bytes, salt_b64, wrapped_dek_by_pw_b64, recovery_key, recovery_wrapped_bundle)
    """
    dek = os.urandom(32)
    salt = os.urandom(16)
    kek_pw = derive_key_argon2id(master_password, salt)
    nonce_pw = os.urandom(12)
    wrapped_pw = base64.b64encode(nonce_pw + AESGCM(kek_pw).encrypt(nonce_pw, dek, b"dfir-dek-pw")).decode("ascii")

    recovery_key = secrets.token_urlsafe(24)
    rec_salt = os.urandom(16)
    kek_rec = derive_key_argon2id(recovery_key, rec_salt)
    nonce_rec = os.urandom(12)
    wrapped_rec = base64.b64encode(
        rec_salt + nonce_rec + AESGCM(kek_rec).encrypt(nonce_rec, dek, b"dfir-dek-rec")
    ).decode("ascii")

    # Store both wrapped blobs joined so either master password or recovery key can recover DEK
    verifier_bundle = f"{wrapped_pw}|{wrapped_rec}"
    recovery_hash = hashlib.sha256(recovery_key.encode("utf-8")).hexdigest()
    return dek, base64.b64encode(salt).decode("ascii"), verifier_bundle, recovery_key, recovery_hash


def unwrap_case_dek(
    *,
    salt_b64: str,
    verifier_bundle: str,
    password: str | None = None,
    recovery_key: str | None = None,
) -> bytes:
    """Recover the 256-bit case DEK using either master password or recovery key."""
    wrapped_pw_b64, wrapped_rec_b64 = verifier_bundle.split("|", 1)
    if password:
        salt = base64.b64decode(salt_b64.encode("ascii"))
        kek = derive_key_argon2id(password, salt)
        raw = base64.b64decode(wrapped_pw_b64.encode("ascii"))
        nonce, ct = raw[:12], raw[12:]
        return AESGCM(kek).decrypt(nonce, ct, b"dfir-dek-pw")
    if recovery_key:
        raw = base64.b64decode(wrapped_rec_b64.encode("ascii"))
        rec_salt, nonce, ct = raw[:16], raw[16:28], raw[28:]
        kek = derive_key_argon2id(recovery_key, rec_salt)
        return AESGCM(kek).decrypt(nonce, ct, b"dfir-dek-rec")
    raise ValueError("Either master password or recovery key must be provided.")


def encrypt_file_aes_gcm(src_path: Path, dest_path: Path, dek: bytes) -> int:
    """Encrypt a file using AES-256-GCM with an authenticated header. Never modifies src_path."""
    plaintext = src_path.read_bytes()
    nonce = os.urandom(12)
    ct = AESGCM(dek).encrypt(nonce, plaintext, MAGIC_HEADER)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    payload = MAGIC_HEADER + nonce + ct
    dest_path.write_bytes(payload)
    return len(payload)


def decrypt_file_aes_gcm(enc_path: Path, dek: bytes) -> bytes:
    """Decrypt an AES-256-GCM encrypted evidence file and return plaintext bytes."""
    raw = enc_path.read_bytes()
    if not raw.startswith(MAGIC_HEADER) or len(raw) < len(MAGIC_HEADER) + 12 + 16:
        raise ValueError("Invalid encrypted evidence format.")
    nonce = raw[len(MAGIC_HEADER) : len(MAGIC_HEADER) + 12]
    ct = raw[len(MAGIC_HEADER) + 12 :]
    return AESGCM(dek).decrypt(nonce, ct, MAGIC_HEADER)
