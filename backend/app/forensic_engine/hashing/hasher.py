import hashlib
from pathlib import Path
from typing import Dict, Tuple

CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming chunks


def compute_file_hashes(file_path: Path) -> Dict[str, str]:
    """Compute SHA-256 and MD5 digests in read-only streaming mode."""
    sha256_ctx = hashlib.sha256()
    md5_ctx = hashlib.md5()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            sha256_ctx.update(chunk)
            md5_ctx.update(chunk)
    return {
        "sha256": sha256_ctx.hexdigest(),
        "md5": md5_ctx.hexdigest(),
    }


def verify_copy_integrity(original_path: Path, working_path: Path) -> Tuple[bool, Dict[str, str], Dict[str, str]]:
    """Verify original and working copies have identical SHA-256 and MD5 hashes."""
    orig = compute_file_hashes(original_path)
    work = compute_file_hashes(working_path)
    match = orig["sha256"] == work["sha256"] and orig["md5"] == work["md5"]
    return match, orig, work
