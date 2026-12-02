import mimetypes
import zipfile
from dataclasses import dataclass
from pathlib import Path


CATEGORY_IMAGES = "Images"
CATEGORY_EXCEL = "Excel"
CATEGORY_PDF = "PDF"
CATEGORY_POWERPOINT = "PowerPoint"
CATEGORY_AUDIO = "Voice / Audio"
CATEGORY_TEXT = "Text"
CATEGORY_VIDEO = "Video"
CATEGORY_ARCHIVES = "Archives"
CATEGORY_OTHER = "Other / Unknown"

ALL_CATEGORIES = [
    CATEGORY_IMAGES,
    CATEGORY_EXCEL,
    CATEGORY_PDF,
    CATEGORY_POWERPOINT,
    CATEGORY_AUDIO,
    CATEGORY_TEXT,
    CATEGORY_VIDEO,
    CATEGORY_ARCHIVES,
    CATEGORY_OTHER,
]

CATEGORY_FOLDER_MAP = {
    CATEGORY_IMAGES: "Images",
    CATEGORY_EXCEL: "Excel",
    CATEGORY_PDF: "PDF",
    CATEGORY_POWERPOINT: "PowerPoint",
    CATEGORY_AUDIO: "Voice_Audio",
    CATEGORY_TEXT: "Text",
    CATEGORY_VIDEO: "Video",
    CATEGORY_ARCHIVES: "Archives",
    CATEGORY_OTHER: "Other_Unknown",
}


@dataclass
class ClassificationResult:
    category: str
    mime_type: str
    detected_signature: str
    extension: str
    suspicious_mismatch: bool
    mismatch_reason: str = ""


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico", ".svg"}
EXCEL_EXTS = {".xlsx", ".xlsm", ".xlsb", ".xls", ".csv", ".ods"}
PDF_EXTS = {".pdf"}
PPT_EXTS = {".pptx", ".pptm", ".ppt", ".odp"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma", ".opus"}
VIDEO_EXTS = {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".mpeg", ".mpg"}
TEXT_EXTS = {".txt", ".log", ".json", ".xml", ".yaml", ".yml", ".md", ".ini", ".cfg", ".conf", ".html", ".htm", ".py", ".js", ".ts", ".ps1", ".sh", ".bat", ".eml", ".msg", ".doc", ".docx", ".rtf"}
ARCHIVE_EXTS = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".tgz"}
EXECUTABLE_EXTS = {".exe", ".dll", ".sys", ".elf", ".so", ".bin", ".msi", ".scr", ".vbs", ".js"}


def _is_probably_text(sample: bytes) -> bool:
    if not sample:
        return True
    if b"\x00" in sample:
        return False
    printable = sum(1 for b in sample if 32 <= b <= 126 or b in (9, 10, 13))
    return (printable / len(sample)) >= 0.85


def _inspect_zip_container(file_path: Path, ext: str) -> ClassificationResult | None:
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            names = set(zf.namelist())
            if any(n.startswith("xl/") for n in names):
                mismatch = ext not in EXCEL_EXTS and ext != ".zip"
                return ClassificationResult(
                    category=CATEGORY_EXCEL,
                    mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    detected_signature="OOXML Spreadsheet (PKZIP)",
                    extension=ext,
                    suspicious_mismatch=mismatch,
                    mismatch_reason="OOXML Excel content disguised under non-spreadsheet extension." if mismatch else "",
                )
            if any(n.startswith("ppt/") for n in names):
                mismatch = ext not in PPT_EXTS and ext != ".zip"
                return ClassificationResult(
                    category=CATEGORY_POWERPOINT,
                    mime_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    detected_signature="OOXML Presentation (PKZIP)",
                    extension=ext,
                    suspicious_mismatch=mismatch,
                    mismatch_reason="OOXML PowerPoint content disguised under non-presentation extension." if mismatch else "",
                )
            if any(n.startswith("word/") for n in names):
                mismatch = ext not in {".docx", ".docm", ".zip"}
                return ClassificationResult(
                    category=CATEGORY_TEXT,
                    mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    detected_signature="OOXML Word Document (PKZIP)",
                    extension=ext,
                    suspicious_mismatch=mismatch,
                    mismatch_reason="OOXML Word content disguised under non-document extension." if mismatch else "",
                )
    except Exception:
        pass
    return None


def classify_evidence_file(file_path: Path, original_filename: str) -> ClassificationResult:
    """Identify category using magic bytes, container inspection, MIME hints, and extension validation."""
    ext = Path(original_filename).suffix.lower()
    with open(file_path, "rb") as f:
        header = f.read(4096)

    # 1. Executable / binary signature check (high forensic interest)
    if header.startswith(b"MZ"):
        mismatch = ext not in EXECUTABLE_EXTS
        return ClassificationResult(
            category=CATEGORY_OTHER,
            mime_type="application/vnd.microsoft.portable-executable",
            detected_signature="PE/COFF Executable (MZ)",
            extension=ext,
            suspicious_mismatch=mismatch,
            mismatch_reason="Executable PE header masquerading with non-executable extension." if mismatch else "Windows PE executable binary.",
        )
    if header.startswith(b"\x7fELF"):
        mismatch = ext not in EXECUTABLE_EXTS and ext != ""
        return ClassificationResult(
            category=CATEGORY_OTHER,
            mime_type="application/x-elf",
            detected_signature="ELF Binary (\\x7fELF)",
            extension=ext,
            suspicious_mismatch=mismatch,
            mismatch_reason="ELF executable masquerading with unexpected extension." if mismatch else "Linux ELF binary.",
        )

    # 2. PDF
    if header.startswith(b"%PDF-"):
        mismatch = ext not in PDF_EXTS
        return ClassificationResult(
            category=CATEGORY_PDF,
            mime_type="application/pdf",
            detected_signature="PDF Document (%PDF-)",
            extension=ext,
            suspicious_mismatch=mismatch,
            mismatch_reason="PDF signature detected under non-.pdf extension." if mismatch else "",
        )

    # 3. Images
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        mismatch = ext not in IMAGE_EXTS
        return ClassificationResult(
            category=CATEGORY_IMAGES,
            mime_type="image/png",
            detected_signature="PNG Image (\\x89PNG)",
            extension=ext,
            suspicious_mismatch=mismatch,
            mismatch_reason="PNG image disguised under non-image extension." if mismatch else "",
        )
    if header.startswith(b"\xff\xd8\xff"):
        mismatch = ext not in IMAGE_EXTS
        return ClassificationResult(
            category=CATEGORY_IMAGES,
            mime_type="image/jpeg",
            detected_signature="JPEG Image (FFD8FF)",
            extension=ext,
            suspicious_mismatch=mismatch,
            mismatch_reason="JPEG image disguised under non-image extension." if mismatch else "",
        )
    if header.startswith((b"GIF87a", b"GIF89a")):
        mismatch = ext not in IMAGE_EXTS
        return ClassificationResult(
            category=CATEGORY_IMAGES,
            mime_type="image/gif",
            detected_signature="GIF Image (GIF8x)",
            extension=ext,
            suspicious_mismatch=mismatch,
            mismatch_reason="GIF image disguised under non-image extension." if mismatch else "",
        )
    if header.startswith(b"BM") and len(header) >= 14:
        mismatch = ext not in IMAGE_EXTS
        return ClassificationResult(
            category=CATEGORY_IMAGES,
            mime_type="image/bmp",
            detected_signature="BMP Image (BM)",
            extension=ext,
            suspicious_mismatch=mismatch,
            mismatch_reason="BMP image disguised under non-image extension." if mismatch else "",
        )
    if header.startswith(b"RIFF") and len(header) >= 12:
        sub = header[8:12]
        if sub == b"WEBP":
            return ClassificationResult(CATEGORY_IMAGES, "image/webp", "RIFF/WEBP Image", ext, ext not in IMAGE_EXTS)
        if sub == b"WAVE":
            return ClassificationResult(CATEGORY_AUDIO, "audio/wav", "RIFF/WAVE Audio", ext, ext not in AUDIO_EXTS)
        if sub == b"AVI ":
            return ClassificationResult(CATEGORY_VIDEO, "video/x-msvideo", "RIFF/AVI Video", ext, ext not in VIDEO_EXTS)
    if header.startswith((b"II*\x00", b"MM\x00*")):
        return ClassificationResult(CATEGORY_IMAGES, "image/tiff", "TIFF Image", ext, ext not in IMAGE_EXTS)

    # 4. Audio & Video containers
    if header.startswith(b"ID3") or (len(header) >= 2 and header[0] == 0xFF and (header[1] & 0xE0) == 0xE0):
        return ClassificationResult(
            category=CATEGORY_AUDIO,
            mime_type="audio/mpeg",
            detected_signature="MP3 Audio (ID3/MPEG Frame)",
            extension=ext,
            suspicious_mismatch=ext not in AUDIO_EXTS,
            mismatch_reason="MP3 audio disguised under unexpected extension." if ext not in AUDIO_EXTS else "",
        )
    if header.startswith(b"fLaC"):
        return ClassificationResult(CATEGORY_AUDIO, "audio/flac", "FLAC Audio (fLaC)", ext, ext not in AUDIO_EXTS)
    if header.startswith(b"OggS"):
        return ClassificationResult(CATEGORY_AUDIO, "audio/ogg", "Ogg Container (OggS)", ext, ext not in (AUDIO_EXTS | VIDEO_EXTS))
    if len(header) >= 12 and header[4:8] == b"ftyp":
        brand = header[8:12]
        if brand in (b"M4A ", b"M4B "):
            return ClassificationResult(CATEGORY_AUDIO, "audio/mp4", f"ISO Base Media Audio ({brand.decode('ascii', 'ignore')})", ext, ext not in AUDIO_EXTS)
        return ClassificationResult(
            category=CATEGORY_VIDEO,
            mime_type="video/mp4",
            detected_signature=f"ISO Base Media Video (ftyp {brand.decode('ascii', 'ignore')})",
            extension=ext,
            suspicious_mismatch=ext not in (VIDEO_EXTS | AUDIO_EXTS),
        )
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        is_webm = b"webm" in header[:64].lower()
        return ClassificationResult(
            category=CATEGORY_VIDEO,
            mime_type="video/webm" if is_webm else "video/x-matroska",
            detected_signature="EBML Matroska/WebM Container",
            extension=ext,
            suspicious_mismatch=ext not in VIDEO_EXTS,
        )

    # 5. ZIP / OOXML containers
    if header.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        ooxml = _inspect_zip_container(file_path, ext)
        if ooxml:
            return ooxml
        mismatch = ext not in (ARCHIVE_EXTS | EXCEL_EXTS | PPT_EXTS | {".docx", ".jar", ".apk"})
        return ClassificationResult(
            category=CATEGORY_ARCHIVES,
            mime_type="application/zip",
            detected_signature="ZIP Archive (PK)",
            extension=ext,
            suspicious_mismatch=mismatch,
            mismatch_reason="ZIP archive disguised under non-archive extension." if mismatch else "",
        )

    # 6. Other Archives
    if header.startswith(b"\x1f\x8b"):
        return ClassificationResult(CATEGORY_ARCHIVES, "application/gzip", "GZIP Archive (1F8B)", ext, ext not in ARCHIVE_EXTS)
    if header.startswith(b"BZh"):
        return ClassificationResult(CATEGORY_ARCHIVES, "application/x-bzip2", "BZip2 Archive (BZh)", ext, ext not in ARCHIVE_EXTS)
    if header.startswith(b"7z\xbc\xaf\x27\x1c"):
        return ClassificationResult(CATEGORY_ARCHIVES, "application/x-7z-compressed", "7-Zip Archive", ext, ext not in ARCHIVE_EXTS)
    if header.startswith((b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")):
        return ClassificationResult(CATEGORY_ARCHIVES, "application/vnd.rar", "RAR Archive", ext, ext not in ARCHIVE_EXTS)

    # 7. Legacy OLE2 Compound Document (.xls, .ppt, .doc)
    if header.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        if ext in EXCEL_EXTS:
            return ClassificationResult(CATEGORY_EXCEL, "application/vnd.ms-excel", "OLE2 Compound Spreadsheet", ext, False)
        if ext in PPT_EXTS:
            return ClassificationResult(CATEGORY_POWERPOINT, "application/vnd.ms-powerpoint", "OLE2 Compound Presentation", ext, False)
        return ClassificationResult(CATEGORY_TEXT, "application/msword", "OLE2 Compound Document", ext, ext not in {".doc", ".msg", ".msi"})

    # 8. Text-based formats (CSV, Logs, JSON, XML, TXT)
    if _is_probably_text(header):
        guessed_mime, _ = mimetypes.guess_type(original_filename)
        if ext == ".csv":
            return ClassificationResult(CATEGORY_EXCEL, "text/csv", "Delimited CSV Text", ext, False)
        return ClassificationResult(
            category=CATEGORY_TEXT,
            mime_type=guessed_mime or "text/plain",
            detected_signature="UTF-8/ASCII Text Stream",
            extension=ext,
            suspicious_mismatch=ext in (IMAGE_EXTS | PDF_EXTS | VIDEO_EXTS | AUDIO_EXTS | ARCHIVE_EXTS),
            mismatch_reason="Plaintext content disguised with binary media/archive extension."
            if ext in (IMAGE_EXTS | PDF_EXTS | VIDEO_EXTS | AUDIO_EXTS | ARCHIVE_EXTS)
            else "",
        )

    # 9. Fallback unknown binary
    guessed_mime, _ = mimetypes.guess_type(original_filename)
    return ClassificationResult(
        category=CATEGORY_OTHER,
        mime_type=guessed_mime or "application/octet-stream",
        detected_signature="Unrecognized Binary Signature",
        extension=ext,
        suspicious_mismatch=ext in (IMAGE_EXTS | PDF_EXTS | TEXT_EXTS),
        mismatch_reason="Unrecognized or corrupted binary structure for declared file extension."
        if ext in (IMAGE_EXTS | PDF_EXTS | TEXT_EXTS)
        else "",
    )
