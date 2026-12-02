import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from PIL import Image, ExifTags
from pypdf import PdfReader
from mutagen import File as MutagenFile
import openpyxl
import docx
import pptx


def _ts_to_utc(ts: Optional[float]) -> Optional[datetime]:
    if ts is None:
        return None
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    except Exception:
        return None


def _dms_to_decimal(dms, ref: Optional[str]) -> Optional[float]:
    try:
        def _ratio(v):
            if hasattr(v, "numerator") and hasattr(v, "denominator"):
                return float(v.numerator) / float(v.denominator) if v.denominator else 0.0
            if isinstance(v, (tuple, list)) and len(v) == 2:
                return float(v[0]) / float(v[1]) if v[1] else 0.0
            return float(v)

        deg = _ratio(dms[0])
        minutes = _ratio(dms[1])
        sec = _ratio(dms[2])
        dec = deg + minutes / 60.0 + sec / 3600.0
        if ref in ("S", "W"):
            dec = -dec
        return round(dec, 7)
    except Exception:
        return None


def _run_exiftool_readonly(file_path: Path) -> Optional[Dict[str, Any]]:
    """Run ExifTool in read-only JSON mode if installed on the host."""
    exe = shutil.which("exiftool")
    if not exe:
        return None
    try:
        proc = subprocess.run(
            [exe, "-j", "-n", "-G", str(file_path)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout)
            if isinstance(data, list) and data:
                return data[0]
    except Exception:
        return None
    return None


def extract_file_metadata(file_path: Path, mime_type: str, extension: str) -> Dict[str, Any]:
    """
    Extract read-only filesystem MACB timestamps, EXIF, GPS, document properties,
    and media codec metadata using ExifTool (if installed) and Python libraries.
    """
    stat = os.stat(file_path)
    birth_ts = getattr(stat, "st_birthtime", None)
    if birth_ts is None and os.name == "nt":
        birth_ts = stat.st_ctime

    result: Dict[str, Any] = {
        "file_created_at": _ts_to_utc(stat.st_ctime),
        "file_modified_at": _ts_to_utc(stat.st_mtime),
        "file_accessed_at": _ts_to_utc(stat.st_atime),
        "file_birth_at": _ts_to_utc(birth_ts),
        "gps_latitude": None,
        "gps_longitude": None,
        "camera_make": None,
        "camera_model": None,
        "device_info": None,
        "author": None,
        "software": None,
        "image_width": None,
        "image_height": None,
        "duration_seconds": None,
        "audio_codec": None,
        "video_codec": None,
        "exiftool_used": False,
        "raw_metadata_json": {
            "file_size_bytes": stat.st_size,
            "mode_octal": oct(stat.st_mode),
            "timezone_assumption": "UTC",
        },
    }

    # 1. Optional ExifTool enrichment
    exiftool_data = _run_exiftool_readonly(file_path)
    if exiftool_data:
        result["exiftool_used"] = True
        result["raw_metadata_json"]["exiftool"] = {
            k: str(v) if not isinstance(v, (str, int, float, bool, type(None))) else v
            for k, v in list(exiftool_data.items())[:80]
        }
        result["camera_make"] = exiftool_data.get("EXIF:Make") or result["camera_make"]
        result["camera_model"] = exiftool_data.get("EXIF:Model") or result["camera_model"]
        result["software"] = exiftool_data.get("EXIF:Software") or exiftool_data.get("PDF:Producer") or result["software"]
        result["author"] = exiftool_data.get("PDF:Author") or exiftool_data.get("XML:Creator") or result["author"]
        if isinstance(exiftool_data.get("EXIF:GPSLatitude"), (int, float)):
            result["gps_latitude"] = float(exiftool_data["EXIF:GPSLatitude"])
        if isinstance(exiftool_data.get("EXIF:GPSLongitude"), (int, float)):
            result["gps_longitude"] = float(exiftool_data["EXIF:GPSLongitude"])

    # 2. Image / EXIF via Pillow
    if mime_type.startswith("image/") or extension in {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp", ".gif"}:
        try:
            with Image.open(file_path) as img:
                result["image_width"], result["image_height"] = img.size
                result["raw_metadata_json"]["image_format"] = img.format
                result["raw_metadata_json"]["image_mode"] = img.mode
                exif = img.getexif()
                if exif:
                    exif_dict: Dict[str, Any] = {}
                    for tag_id, val in exif.items():
                        tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))
                        exif_dict[tag_name] = str(val)[:200]
                    result["camera_make"] = result["camera_make"] or exif_dict.get("Make")
                    result["camera_model"] = result["camera_model"] or exif_dict.get("Model")
                    result["software"] = result["software"] or exif_dict.get("Software")
                    result["author"] = result["author"] or exif_dict.get("Artist")
                    if result["camera_make"] or result["camera_model"]:
                        result["device_info"] = f"{result['camera_make'] or ''} {result['camera_model'] or ''}".strip()
                    gps_ifd = exif.get_ifd(0x8825) if hasattr(exif, "get_ifd") else None
                    if gps_ifd:
                        lat = _dms_to_decimal(gps_ifd.get(2), gps_ifd.get(1))
                        lon = _dms_to_decimal(gps_ifd.get(4), gps_ifd.get(3))
                        if lat is not None:
                            result["gps_latitude"] = lat
                        if lon is not None:
                            result["gps_longitude"] = lon
                    result["raw_metadata_json"]["exif"] = exif_dict
        except Exception as exc:
            result["raw_metadata_json"]["image_parse_warning"] = str(exc)

    # 3. PDF metadata
    elif mime_type == "application/pdf" or extension == ".pdf":
        try:
            reader = PdfReader(str(file_path))
            meta = reader.metadata or {}
            result["author"] = result["author"] or (str(meta.get("/Author")) if meta.get("/Author") else None)
            result["software"] = result["software"] or (str(meta.get("/Producer") or meta.get("/Creator")) if (meta.get("/Producer") or meta.get("/Creator")) else None)
            result["raw_metadata_json"]["pdf"] = {
                "page_count": len(reader.pages),
                "is_encrypted": reader.is_encrypted,
                "title": str(meta.get("/Title", "")),
                "creator": str(meta.get("/Creator", "")),
                "producer": str(meta.get("/Producer", "")),
            }
        except Exception as exc:
            result["raw_metadata_json"]["pdf_parse_warning"] = str(exc)

    # 4. Office OOXML metadata
    elif extension in {".xlsx", ".xlsm"}:
        try:
            wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            props = wb.properties
            result["author"] = result["author"] or props.creator
            result["software"] = result["software"] or "Microsoft Excel / OOXML"
            result["raw_metadata_json"]["excel"] = {
                "sheet_names": wb.sheetnames,
                "creator": props.creator,
                "last_modified_by": props.lastModifiedBy,
                "created": props.created.isoformat() if props.created else None,
            }
            wb.close()
        except Exception as exc:
            result["raw_metadata_json"]["excel_parse_warning"] = str(exc)

    elif extension == ".docx":
        try:
            doc = docx.Document(str(file_path))
            cp = doc.core_properties
            result["author"] = result["author"] or cp.author
            result["software"] = result["software"] or "Microsoft Word / OOXML"
            result["raw_metadata_json"]["word"] = {
                "paragraphs": len(doc.paragraphs),
                "author": cp.author,
                "last_modified_by": cp.last_modified_by,
                "revision": cp.revision,
            }
        except Exception as exc:
            result["raw_metadata_json"]["docx_parse_warning"] = str(exc)

    elif extension == ".pptx":
        try:
            prs = pptx.Presentation(str(file_path))
            cp = prs.core_properties
            result["author"] = result["author"] or cp.author
            result["software"] = result["software"] or "Microsoft PowerPoint / OOXML"
            result["raw_metadata_json"]["powerpoint"] = {
                "slide_count": len(prs.slides),
                "author": cp.author,
                "last_modified_by": cp.last_modified_by,
            }
        except Exception as exc:
            result["raw_metadata_json"]["pptx_parse_warning"] = str(exc)

    # 5. Audio / Video metadata via Mutagen
    elif mime_type.startswith(("audio/", "video/")) or extension in {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".mp4", ".mkv", ".avi", ".mov"}:
        try:
            media = MutagenFile(str(file_path))
            if media is not None:
                if getattr(media, "info", None):
                    info = media.info
                    if getattr(info, "length", None):
                        result["duration_seconds"] = round(float(info.length), 2)
                    if mime_type.startswith("audio/"):
                        result["audio_codec"] = type(info).__name__
                    else:
                        result["video_codec"] = type(info).__name__
                    result["raw_metadata_json"]["media_info"] = {
                        "length_sec": getattr(info, "length", None),
                        "bitrate": getattr(info, "bitrate", None),
                        "sample_rate": getattr(info, "sample_rate", None),
                        "channels": getattr(info, "channels", None),
                    }
                if media.tags:
                    result["raw_metadata_json"]["media_tags"] = {str(k): str(v)[:150] for k, v in list(media.tags.items())[:25]}
        except Exception as exc:
            result["raw_metadata_json"]["media_parse_warning"] = str(exc)

    return result
