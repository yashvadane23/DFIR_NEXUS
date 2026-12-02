import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

MAX_ARCHIVE_EXTRACT_BYTES = 500 * 1024 * 1024  # 500 MB zip-bomb guard


@dataclass
class CompressionResult:
    archive_path: Path
    original_size_bytes: int
    compressed_size_bytes: int
    compression_ratio: float
    file_count: int


def create_case_zip_archive(
    source_files: List[Tuple[Path, str]],
    archive_path: Path,
) -> CompressionResult:
    """Create a ZIP archive from evidence files without modifying or deleting any original."""
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    orig_total = 0
    count = 0
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for src, arcname in source_files:
            if src.exists() and src.is_file():
                orig_total += src.stat().st_size
                zf.write(src, arcname=arcname)
                count += 1
    comp_size = archive_path.stat().st_size if archive_path.exists() else 0
    ratio = round((1.0 - (comp_size / orig_total)) * 100.0, 2) if orig_total > 0 else 0.0
    return CompressionResult(
        archive_path=archive_path,
        original_size_bytes=orig_total,
        compressed_size_bytes=comp_size,
        compression_ratio=ratio,
        file_count=count,
    )


def safe_extract_zip(zip_path: Path, dest_dir: Path) -> List[Path]:
    """Safely extract a ZIP archive with path traversal (Zip-Slip) and Zip-Bomb checks."""
    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)
    extracted: List[Path] = []
    total_uncompressed = 0

    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            total_uncompressed += info.file_size
            if total_uncompressed > MAX_ARCHIVE_EXTRACT_BYTES:
                raise ValueError("Archive exceeds maximum safe uncompressed extraction threshold (500 MB).")
            target = (dest_resolved / info.filename).resolve()
            if dest_resolved != target and dest_resolved not in target.parents:
                raise ValueError(f"Unsafe path in archive rejected: {info.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src_stream, open(target, "wb") as out_stream:
                out_stream.write(src_stream.read())
            extracted.append(target)
    return extracted
