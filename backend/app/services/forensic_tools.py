import importlib.util
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List

FORENSIC_TOOLS_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "sleuthkit_fls",
        "name": "The Sleuth Kit (fls / mmls)",
        "category": "Disk Forensics",
        "binary": "fls",
        "description": "List file and directory names in disk images and recover deleted inode entries.",
        "purpose": "Partition inspection and deleted file enumeration on raw/E01 disk images.",
        "supported_types": [".dd", ".raw", ".img", ".e01", ".iso"],
        "install_info": "Linux/Kali: sudo apt install sleuthkit | Windows: Download SleuthKit Win32 binaries and add to PATH.",
        "docs_url": "https://www.sleuthkit.org/sleuthkit/docs.php",
        "safe_args_template": ["-V"],
    },
    {
        "id": "fsstat",
        "name": "TSK File System Stat (fsstat)",
        "category": "File System Analysis",
        "binary": "fsstat",
        "description": "Display detailed metadata about NTFS, FAT32, EXT4, and APFS file system superblocks.",
        "purpose": "Inspect cluster sizes, volume serials, and file system journal integrity.",
        "supported_types": [".dd", ".raw", ".img"],
        "install_info": "Included in sleuthkit package (apt install sleuthkit).",
        "docs_url": "https://wiki.sleuthkit.org/index.php?title=Fsstat",
        "safe_args_template": ["-V"],
    },
    {
        "id": "volatility3",
        "name": "Volatility 3 (vol)",
        "category": "Memory Forensics",
        "binary": "vol",
        "description": "Volatile RAM dump analysis framework for process, DLL, network socket, and rootkit extraction.",
        "purpose": "Analyze Windows/Linux/macOS memory dumps (.raw, .vmem, .dmp).",
        "supported_types": [".raw", ".vmem", ".dmp", ".lime"],
        "install_info": "pip install volatility3 (ensure 'vol' executable is in PATH).",
        "docs_url": "https://volatility3.readthedocs.io/",
        "safe_args_template": ["--help"],
    },
    {
        "id": "tshark",
        "name": "TShark (Wireshark CLI)",
        "category": "Network Forensics",
        "binary": "tshark",
        "description": "Deep packet inspection and protocol dissection for PCAP/PCAPNG captures.",
        "purpose": "Extract HTTP objects, DNS queries, TLS handshakes, and lateral movement flows.",
        "supported_types": [".pcap", ".pcapng", ".cap"],
        "install_info": "Kali/Ubuntu: sudo apt install tshark | Windows: Install Wireshark and add installation folder to PATH.",
        "docs_url": "https://www.wireshark.org/docs/man-pages/tshark.html",
        "safe_args_template": ["--version"],
    },
    {
        "id": "adb",
        "name": "Android Debug Bridge (adb)",
        "category": "Mobile Forensics",
        "binary": "adb",
        "description": "Acquire logical artifacts, bugreports, and package inventories from authorized Android devices.",
        "purpose": "Mobile logical extraction and device diagnostics.",
        "supported_types": [".ab", ".apk", ".tar"],
        "install_info": "Kali: sudo apt install adb | Windows: Android SDK Platform Tools.",
        "docs_url": "https://developer.android.com/tools/adb",
        "safe_args_template": ["version"],
    },
    {
        "id": "python_email_parser",
        "name": "DFIR-NEXUS Email Header & MIME Analyzer",
        "category": "Email Forensics",
        "python_module": "email",
        "description": "Built-in RFC 5322 email header, SPF/DKIM trace, and MIME attachment analyzer.",
        "purpose": "Inspect .eml message hops, spoofing indicators, and embedded attachments.",
        "supported_types": [".eml", ".msg", ".txt"],
        "install_info": "Built-in to DFIR-NEXUS Python runtime.",
        "docs_url": "https://docs.python.org/3/library/email.html",
    },
    {
        "id": "sqlite3_browser",
        "name": "SQLite3 Browser Artifact Inspector",
        "category": "Browser Forensics",
        "python_module": "sqlite3",
        "description": "Read-only inspection of Chromium/Firefox SQLite History, Cookies, and Downloads databases.",
        "purpose": "Extract browser visit timestamps and download URLs from Places/History SQLite DBs.",
        "supported_types": [".sqlite", ".db", ".sqlite3"],
        "install_info": "Built-in to DFIR-NEXUS Python runtime.",
        "docs_url": "https://www.sqlite.org/docs.html",
    },
    {
        "id": "pillow_image_forensics",
        "name": "Pillow EXIF & Image Structure Analyzer",
        "category": "Image Forensics",
        "python_module": "PIL",
        "description": "Read-only image header, dimensions, color space, and EXIF/GPS IFD extractor.",
        "purpose": "Verify image authenticity, dimensions, camera make/model, and GPS tags.",
        "supported_types": [".jpg", ".jpeg", ".png", ".tiff", ".webp", ".bmp"],
        "install_info": "Installed via Pillow in backend requirements.txt.",
        "docs_url": "https://pillow.readthedocs.io/",
    },
    {
        "id": "yara",
        "name": "YARA Pattern Scanner",
        "category": "Malware Analysis",
        "binary": "yara",
        "description": "Pattern matching engine for malware family classification and IOC detection.",
        "purpose": "Scan evidence copies against compiled YARA rules.",
        "supported_types": [".exe", ".dll", ".elf", ".pdf", ".doc", ".bin"],
        "install_info": "Kali/Ubuntu: sudo apt install yara | Windows: Download YARA release binaries.",
        "docs_url": "https://yara.readthedocs.io/",
        "safe_args_template": ["--version"],
    },
    {
        "id": "dfir_hasher",
        "name": "DFIR-NEXUS Dual Hasher (SHA-256 / MD5)",
        "category": "Hashing & Integrity",
        "python_module": "hashlib",
        "description": "Streaming cryptographic SHA-256 and legacy MD5 verification engine.",
        "purpose": "Compute and verify tamper-evident evidence digests.",
        "supported_types": ["*"],
        "install_info": "Built-in to DFIR-NEXUS forensic engine.",
        "docs_url": "https://docs.python.org/3/library/hashlib.html",
    },
    {
        "id": "exiftool",
        "name": "ExifTool (Phil Harvey)",
        "category": "Metadata Analysis",
        "binary": "exiftool",
        "description": "Industry-standard read-only metadata reader for images, PDFs, audio, video, and documents.",
        "purpose": "Extract deep EXIF, XMP, IPTC, QuickTime, and PDF tags.",
        "supported_types": [".jpg", ".png", ".pdf", ".mp4", ".mp3", ".docx", ".xlsx"],
        "install_info": "Kali/Ubuntu: sudo apt install libimage-exiftool-perl | Windows: Download exiftool.exe and add to PATH.",
        "docs_url": "https://exiftool.org/",
        "safe_args_template": ["-ver"],
    },
    {
        "id": "dc3dd",
        "name": "dc3dd / dd Forensic Imager",
        "category": "Evidence Acquisition",
        "binary": "dc3dd",
        "description": "Patched GNU dd with on-the-fly hashing, error logging, and wipe/split acquisition support.",
        "purpose": "Bit-stream forensic acquisition from physical/logical block devices.",
        "supported_types": ["block-device", ".dd", ".raw"],
        "install_info": "Kali/Ubuntu: sudo apt install dc3dd (Linux acquisition hosts only).",
        "docs_url": "https://sourceforge.net/projects/dc3dd/",
        "safe_args_template": ["--version"],
    },
]


def get_forensic_tools_status() -> List[Dict[str, Any]]:
    """Inspect real host installation status for every cataloged forensic tool."""
    items = []
    for tool in FORENSIC_TOOLS_CATALOG:
        binary = tool.get("binary")
        py_mod = tool.get("python_module")
        installed = False
        resolved_path = None
        if binary:
            found = shutil.which(binary)
            if found:
                installed = True
                resolved_path = found
        elif py_mod:
            spec = importlib.util.find_spec(py_mod)
            if spec is not None:
                installed = True
                resolved_path = f"python:{py_mod}"

        items.append(
            {
                "id": tool["id"],
                "name": tool["name"],
                "category": tool["category"],
                "description": tool["description"],
                "purpose": tool["purpose"],
                "supported_types": tool["supported_types"],
                "install_info": tool["install_info"],
                "docs_url": tool["docs_url"],
                "installed": installed,
                "execution_status": "Ready (Installed)" if installed else "Not Installed on Host",
                "resolved_path": resolved_path,
            }
        )
    return items


def execute_installed_tool(tool_id: str, evidence_path: Path | None = None) -> Dict[str, Any]:
    """
    Execute an actually installed tool in read-only mode.
    Refuses to simulate output if the tool binary is not installed.
    """
    tool = next((t for t in FORENSIC_TOOLS_CATALOG if t["id"] == tool_id), None)
    if not tool:
        raise ValueError(f"Unknown forensic tool ID: {tool_id}")

    # Built-in Python engines
    if tool_id == "dfir_hasher":
        if not evidence_path or not evidence_path.exists():
            return {"tool_id": tool_id, "executed": True, "status": "Ready", "output": "DFIR-NEXUS Streaming SHA-256/MD5 Engine operational."}
        from app.forensic_engine.hashing.hasher import compute_file_hashes

        hashes = compute_file_hashes(evidence_path)
        return {"tool_id": tool_id, "executed": True, "status": "Success", "output": f"SHA-256: {hashes['sha256']}\nMD5:     {hashes['md5']}"}

    if tool_id == "pillow_image_forensics":
        if not evidence_path or not evidence_path.exists():
            return {"tool_id": tool_id, "executed": True, "status": "Ready", "output": "Pillow Image Forensics module loaded."}
        from app.forensic_engine.metadata.extractor import extract_file_metadata

        meta = extract_file_metadata(evidence_path, "image/unknown", evidence_path.suffix.lower())
        return {"tool_id": tool_id, "executed": True, "status": "Success", "output": str(meta)}

    if tool_id == "python_email_parser":
        if not evidence_path or not evidence_path.exists():
            return {"tool_id": tool_id, "executed": True, "status": "Ready", "output": "Python RFC5322 Email Parser operational."}
        import email
        from email import policy

        msg = email.message_from_bytes(evidence_path.read_bytes(), policy=policy.default)
        headers = {k: str(v) for k, v in list(msg.items())[:20]}
        return {"tool_id": tool_id, "executed": True, "status": "Success", "output": f"Parsed Headers: {headers}"}

    if tool_id == "sqlite3_browser":
        if not evidence_path or not evidence_path.exists():
            return {"tool_id": tool_id, "executed": True, "status": "Ready", "output": "SQLite3 Read-Only Inspector operational."}
        import sqlite3

        conn = sqlite3.connect(f"file:{evidence_path}?mode=ro", uri=True)
        try:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            return {"tool_id": tool_id, "executed": True, "status": "Success", "output": f"SQLite Tables: {tables}"}
        finally:
            conn.close()

    binary = tool.get("binary")
    exe = shutil.which(binary) if binary else None
    if not exe:
        return {
            "tool_id": tool_id,
            "executed": False,
            "status": "Not Installed",
            "output": f"Tool '{tool['name']}' is not installed or not in PATH. Execution refused (simulation disabled). {tool['install_info']}",
        }

    args = [exe]
    if tool_id == "exiftool" and evidence_path and evidence_path.exists():
        args.extend(["-j", str(evidence_path)])
    elif tool_id == "tshark" and evidence_path and evidence_path.exists():
        args.extend(["-r", str(evidence_path), "-c", "25"])
    elif tool_id == "fls" and evidence_path and evidence_path.exists():
        args.extend(["-r", str(evidence_path)])
    else:
        args.extend(tool.get("safe_args_template", ["--version"]))

    proc = subprocess.run(args, capture_output=True, text=True, timeout=20, check=False)
    return {
        "tool_id": tool_id,
        "executed": True,
        "status": "Success" if proc.returncode == 0 else f"Exited ({proc.returncode})",
        "output": (proc.stdout or proc.stderr or "").strip()[:8000],
    }
