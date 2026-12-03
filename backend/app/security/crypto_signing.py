import base64
import hashlib
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Tuple

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.x509.oid import NameOID
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.models.auth import User
from app.models.reporting import DigitalSignature

_signing_lock = threading.RLock()


def _server_key_wrapping_key() -> bytes:
    secret = settings.resolve_jwt_secret().encode("utf-8")
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"dfir-nexus-signing-key-wrap-v1",
        info=b"ed25519-key-protection",
    )
    return hkdf.derive(secret)


def _encrypt_private_key_pem(pem_bytes: bytes) -> str:
    key = _server_key_wrapping_key()
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, pem_bytes, b"dfir-nexus-signer-key")
    return base64.b64encode(nonce + ct).decode("ascii")


def _decrypt_private_key_pem(token_b64: str) -> bytes:
    raw = base64.b64decode(token_b64.encode("ascii"))
    nonce, ct = raw[:12], raw[12:]
    key = _server_key_wrapping_key()
    return AESGCM(key).decrypt(nonce, ct, b"dfir-nexus-signer-key")


def _ensure_platform_ca() -> Tuple[ed25519.Ed25519PrivateKey, x509.Certificate]:
    """Load or create the DFIR-NEXUS local X.509 Root CA used to issue investigator signing certs."""
    with _signing_lock:
        settings.ensure_storage_dirs()
        ca_key_path = settings.keys_dir / "dfir_nexus_ca.key.enc"
        ca_cert_path = settings.keys_dir / "dfir_nexus_ca.crt"

        if ca_key_path.exists() and ca_cert_path.exists():
            priv_pem = _decrypt_private_key_pem(ca_key_path.read_text(encoding="utf-8"))
            ca_key = serialization.load_pem_private_key(priv_pem, password=None)
            ca_cert = x509.load_pem_x509_certificate(ca_cert_path.read_bytes())
            return ca_key, ca_cert

        ca_key = ed25519.Ed25519PrivateKey.generate()
        subject = issuer = x509.Name(
            [
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "DFIR-NEXUS Forensic Authority"),
                x509.NameAttribute(NameOID.COMMON_NAME, "DFIR-NEXUS Internal Signing CA"),
            ]
        )
        now = datetime.now(timezone.utc)
        ca_cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(ca_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .sign(ca_key, algorithm=None)
        )
        priv_pem = ca_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        ca_key_path.write_text(_encrypt_private_key_pem(priv_pem), encoding="utf-8")
        ca_cert_path.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
        return ca_key, ca_cert


def ensure_user_signing_identity(db: Session, user: User) -> Tuple[ed25519.Ed25519PrivateKey, str, str]:
    """Ensure the investigator/admin has an Ed25519 keypair and X.509 signing certificate."""
    with _signing_lock:
        db.refresh(user)
        if user.signing_private_key_enc and user.signing_public_key_pem:
            priv_pem = _decrypt_private_key_pem(user.signing_private_key_enc)
            priv_key = serialization.load_pem_private_key(priv_pem, password=None)
            cert_path = settings.keys_dir / f"user_{user.id}_cert.pem"
            if cert_path.exists():
                cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
                return priv_key, user.signing_public_key_pem, hex(cert.serial_number)

        priv_key = ed25519.Ed25519PrivateKey.generate()
        pub_pem = priv_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")
        priv_pem = priv_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )

        ca_key, ca_cert = _ensure_platform_ca()
        now = datetime.now(timezone.utc)
        subject = x509.Name(
            [
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "DFIR-NEXUS Forensic Unit"),
                x509.NameAttribute(NameOID.COMMON_NAME, f"{user.full_name} ({user.username})"),
                x509.NameAttribute(NameOID.EMAIL_ADDRESS, user.email),
            ]
        )
        user_cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(ca_cert.subject)
            .public_key(priv_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=1095))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(ca_key, algorithm=None)
        )
        cert_path = settings.keys_dir / f"user_{user.id}_cert.pem"
        cert_path.write_bytes(user_cert.public_bytes(serialization.Encoding.PEM))

        user.signing_public_key_pem = pub_pem
        user.signing_private_key_enc = _encrypt_private_key_pem(priv_pem)
        db.add(user)
        db.flush()
        return priv_key, pub_pem, hex(user_cert.serial_number)


def sign_artifact_digest(
    db: Session,
    signer: User,
    target_type: str,
    target_uid: str,
    target_sha256: str,
) -> DigitalSignature:
    """Create a cryptographic Ed25519 digital signature over target_type:target_uid:target_sha256."""
    priv_key, pub_pem, cert_serial = ensure_user_signing_identity(db, signer)
    payload = f"DFIR-NEXUS|{target_type}|{target_uid}|{target_sha256}".encode("utf-8")
    sig_bytes = priv_key.sign(payload)
    sig_b64 = base64.b64encode(sig_bytes).decode("ascii")

    record = DigitalSignature(
        signature_uid=f"SIG-{uuid.uuid4().hex[:12].upper()}",
        signer_user_id=signer.id,
        signer_name=signer.full_name,
        algorithm="Ed25519",
        public_key_pem=pub_pem,
        certificate_serial=cert_serial,
        target_type=target_type,
        target_uid=target_uid,
        target_sha256=target_sha256,
        signature_b64=sig_b64,
    )
    db.add(record)
    db.flush()
    return record


def verify_digital_signature(sig_record: DigitalSignature, actual_file_sha256: str | None = None) -> bool:
    """Verify the Ed25519 cryptographic signature and optionally compare against a computed file SHA-256."""
    try:
        if actual_file_sha256 is not None and actual_file_sha256.lower() != sig_record.target_sha256.lower():
            return False
        pub_key = serialization.load_pem_public_key(sig_record.public_key_pem.encode("ascii"))
        payload = f"DFIR-NEXUS|{sig_record.target_type}|{sig_record.target_uid}|{sig_record.target_sha256}".encode("utf-8")
        sig_bytes = base64.b64decode(sig_record.signature_b64.encode("ascii"))
        pub_key.verify(sig_bytes, payload)
        return True
    except Exception:
        return False


def compute_bytes_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
