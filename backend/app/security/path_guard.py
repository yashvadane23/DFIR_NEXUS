import re
from pathlib import Path
from fastapi import HTTPException, status

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]")


def sanitize_filename(filename: str) -> str:
    """Strip directory components and dangerous characters to prevent path traversal."""
    base = Path(filename or "evidence.bin").name
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        cleaned = "evidence_file.bin"
    return cleaned[:200]


def ensure_within_directory(base_dir: Path, target_path: Path) -> Path:
    """Ensure resolved target_path resides strictly inside resolved base_dir."""
    resolved_base = base_dir.resolve()
    resolved_target = target_path.resolve()
    if resolved_base != resolved_target and resolved_base not in resolved_target.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Path traversal detected: access outside storage root is prohibited.",
        )
    return resolved_target
