import React, { useEffect, useState } from "react";
import { Camera, FileSearch, MapPin, User as UserIcon } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest } from "../services/api";
import { EvidenceItem } from "../types";

export const MetadataPage: React.FC = () => {
  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [selected, setSelected] = useState<EvidenceItem | null>(null);

  useEffect(() => {
    apiRequest<{ items: EvidenceItem[] }>("/evidence?limit=200").then((r) => {
      setItems(r.items);
      if (r.items.length > 0) setSelected(r.items[0]);
    });
  }, []);

  const m = selected?.metadata;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold">
          Metadata &amp; <span className="text-[#DC143C]">EXIF Extraction</span>
        </h1>
        <p className="text-xs text-[#B59CA6]">
          Read-only extraction of EXIF camera info, GPS coordinates, document authorship, audio/video codecs, and MACB timestamps
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-2 max-h-[680px] overflow-y-auto pr-1">
          {items.map((ev) => (
            <GlassCard
              key={ev.id}
              onClick={() => setSelected(ev)}
              className={`p-3.5 ${selected?.id === ev.id ? "border-[#DC143C]" : ""}`}
            >
              <div className="text-[10px] font-bold text-[#DC143C]">{ev.evidence_uid}</div>
              <div className="font-heading text-xs font-bold truncate">{ev.original_filename}</div>
              <div className="text-[11px] text-[#B59CA6]">{ev.category} • {ev.case_code}</div>
            </GlassCard>
          ))}
        </div>

        <div className="lg:col-span-2">
          {selected && m ? (
            <GlassCard hover={false} className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#59434D]/35 pb-3">
                <div>
                  <h2 className="font-heading text-base font-bold flex items-center gap-2">
                    <FileSearch className="h-4 w-4 text-[#DC143C]" /> {selected.original_filename}
                  </h2>
                  <p className="text-[11px] text-[#B59CA6]">
                    ExifTool Engine: {m.exiftool_used ? "Active (ExifTool + Python)" : "Python Read-Only Extractors"}
                  </p>
                </div>
                <span className="text-xs px-3 py-1 rounded-full bg-[#59434D]/25 border border-[#59434D]/60">
                  {selected.file_size_bytes.toLocaleString()} bytes
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                <div className="rounded-xl bg-[#59434D]/15 p-3.5 space-y-1.5">
                  <div className="font-heading font-bold text-[#DC143C] flex items-center gap-1.5">
                    <Camera className="h-3.5 w-3.5" /> Device &amp; Media Properties
                  </div>
                  <div><span className="text-[#B59CA6]">Camera / Device:</span> {m.device_info || m.camera_model || "N/A"}</div>
                  <div><span className="text-[#B59CA6]">Dimensions:</span> {m.image_width ? `${m.image_width} x ${m.image_height}` : "N/A"}</div>
                  <div><span className="text-[#B59CA6]">Duration:</span> {m.duration_seconds ? `${m.duration_seconds}s` : "N/A"}</div>
                  <div><span className="text-[#B59CA6]">Audio / Video Codec:</span> {m.audio_codec || m.video_codec || "N/A"}</div>
                </div>

                <div className="rounded-xl bg-[#59434D]/15 p-3.5 space-y-1.5">
                  <div className="font-heading font-bold text-[#DC143C] flex items-center gap-1.5">
                    <UserIcon className="h-3.5 w-3.5" /> Document &amp; Geolocation
                  </div>
                  <div><span className="text-[#B59CA6]">Author:</span> {m.author || "N/A"}</div>
                  <div><span className="text-[#B59CA6]">Software:</span> {m.software || "N/A"}</div>
                  <div className="flex items-center gap-1">
                    <MapPin className="h-3.5 w-3.5 text-[#DC143C]" />
                    <span className="text-[#B59CA6]">GPS:</span>
                    {m.gps_latitude !== null ? `${m.gps_latitude}, ${m.gps_longitude}` : "No GPS EXIF tags"}
                  </div>
                </div>
              </div>

              <div className="rounded-xl bg-[#59434D]/15 p-3.5 text-xs grid grid-cols-2 md:grid-cols-4 gap-3">
                <div><div className="text-[10px] text-[#B59CA6]">Created (C)</div><div className="font-mono text-[11px]">{m.file_created_at || "N/A"}</div></div>
                <div><div className="text-[10px] text-[#B59CA6]">Modified (M)</div><div className="font-mono text-[11px]">{m.file_modified_at || "N/A"}</div></div>
                <div><div className="text-[10px] text-[#B59CA6]">Accessed (A)</div><div className="font-mono text-[11px]">{m.file_accessed_at || "N/A"}</div></div>
                <div><div className="text-[10px] text-[#B59CA6]">Birth (B)</div><div className="font-mono text-[11px]">{m.file_birth_at || "N/A"}</div></div>
              </div>

              <div>
                <h3 className="font-heading text-xs font-bold uppercase tracking-wider text-[#B59CA6] mb-2">
                  Raw Extracted Metadata JSON
                </h3>
                <pre className="rounded-xl bg-[#09090B] border border-[#59434D]/50 p-3 text-[11px] text-[#D4C8CE] max-h-64 overflow-auto">
                  {JSON.stringify(m.raw_metadata, null, 2)}
                </pre>
              </div>
            </GlassCard>
          ) : (
            <GlassCard hover={false}>
              <p className="text-xs text-[#B59CA6]">No metadata records available. Ingest evidence to inspect metadata.</p>
            </GlassCard>
          )}
        </div>
      </div>
    </div>
  );
};
