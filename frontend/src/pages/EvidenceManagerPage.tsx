import React, { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Download, Eye, FileSpreadsheet, LockOpen, Search, ShieldAlert } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { API_BASE, apiRequest, downloadWithAuth, getAuthToken } from "../services/api";
import { CaseItem, EvidenceItem } from "../types";

export const EvidenceManagerPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const initialSearch = searchParams.get("search") || "";

  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [caseFilter, setCaseFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [search, setSearch] = useState(initialSearch);
  const [selected, setSelected] = useState<EvidenceItem | null>(null);
  const [previewText, setPreviewText] = useState<string | null>(null);
  const [previewImageUrl, setPreviewImageUrl] = useState<string | null>(null);
  const [previewPdfUrl, setPreviewPdfUrl] = useState<string | null>(null);
  const [decryptKey, setDecryptKey] = useState("");
  const [decryptMode, setDecryptMode] = useState<"password" | "recovery_key">("password");
  const [msg, setMsg] = useState("");
  const activeBlobUrlRef = useRef<string | null>(null);

  const revokePreviewUrl = () => {
    if (activeBlobUrlRef.current) {
      URL.revokeObjectURL(activeBlobUrlRef.current);
      activeBlobUrlRef.current = null;
    }
  };

  useEffect(() => {
    return () => revokePreviewUrl();
  }, []);

  const loadData = useCallback(async (searchOverride?: string) => {
    try {
      const qVal = searchOverride !== undefined ? searchOverride : search;
      const params = new URLSearchParams();
      if (caseFilter) params.set("case_id", caseFilter);
      if (categoryFilter) params.set("category", categoryFilter);
      if (qVal.trim()) params.set("search", qVal.trim());
      const [evRes, caseRes] = await Promise.all([
        apiRequest<{ items: EvidenceItem[] }>(`/evidence?${params.toString()}`),
        apiRequest<{ items: CaseItem[] }>("/cases?limit=200"),
      ]);
      setEvidence(evRes.items);
      setCases(caseRes.items);
    } catch (err: unknown) {
      setMsg(err instanceof Error ? err.message : "Failed to load evidence.");
    }
  }, [caseFilter, categoryFilter, search]);

  useEffect(() => {
    const paramSearch = searchParams.get("search") || "";
    if (paramSearch && paramSearch !== search) {
      setSearch(paramSearch);
      loadData(paramSearch);
    } else {
      loadData();
    }
  }, [caseFilter, categoryFilter, searchParams]);

  const handlePreview = async (item: EvidenceItem) => {
    revokePreviewUrl();
    setSelected(item);
    setPreviewText(null);
    setPreviewImageUrl(null);
    setPreviewPdfUrl(null);
    setMsg("");
    try {
      const token = getAuthToken();
      const res = await fetch(`${API_BASE}/evidence/${item.id}/preview`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        throw new Error(`Preview failed (${res.status})`);
      }
      const ct = res.headers.get("content-type") || "";
      if (ct.includes("application/json")) {
        const j = await res.json();
        setPreviewText(j.content || j.message);
      } else if (ct.startsWith("image/")) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        activeBlobUrlRef.current = url;
        setPreviewImageUrl(url);
      } else if (ct.includes("application/pdf")) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        activeBlobUrlRef.current = url;
        setPreviewPdfUrl(url);
      } else {
        setPreviewText(`Binary preview available via download (${ct}).`);
      }
    } catch (err: unknown) {
      setPreviewText(err instanceof Error ? err.message : "Unable to preview file.");
    }
  };

  const handleDecryptDownload = async () => {
    if (!selected || !decryptKey) return;
    setMsg("");
    try {
      const token = getAuthToken();
      const body =
        decryptMode === "password" ? { password: decryptKey } : { recovery_key: decryptKey };
      const res = await fetch(`${API_BASE}/evidence/${selected.id}/decrypt`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Decryption failed.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `decrypted_${selected.original_filename}`;
      a.click();
      URL.revokeObjectURL(url);
      setMsg("AES-256-GCM decryption verified and downloaded.");
    } catch (err: unknown) {
      setMsg(err instanceof Error ? err.message : "Decryption failed.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-bold">
            Evidence <span className="text-[#DC143C]">Manager</span>
          </h1>
          <p className="text-xs text-[#B59CA6]">
            Centralized inventory of immutable original &amp; working evidence artifacts across all cases
          </p>
        </div>

        <button
          onClick={() =>
            downloadWithAuth("/evidence/export-inventory", "dfir_nexus_evidence_inventory.csv").catch((err) =>
              setMsg(err instanceof Error ? err.message : "Export failed.")
            )
          }
          className="btn-ash px-4 py-2 rounded-xl text-xs font-semibold flex items-center gap-2"
        >
          <FileSpreadsheet className="h-4 w-4 text-[#DC143C]" /> Export Inventory CSV
        </button>
      </div>

      {/* Filters */}
      <GlassCard hover={false} className="p-4">
        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <div className="relative md:col-span-2 flex gap-2">
            <div className="relative flex-1">
              <Search className="h-4 w-4 text-[#B59CA6] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && loadData()}
                placeholder="Search filename, EVD ID, SHA-256, or MD5 hash..."
                className="glass-input w-full rounded-xl pl-9 pr-3 py-2 text-xs"
              />
            </div>
            <button onClick={() => loadData()} className="btn-crimson px-3.5 py-2 rounded-xl text-xs font-semibold">
              Search
            </button>
          </div>
          <select value={caseFilter} onChange={(e) => setCaseFilter(e.target.value)} className="glass-input rounded-xl px-3 py-2 text-xs">
            <option value="">All Cases</option>
            {cases.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.case_code} — {c.title}
              </option>
            ))}
          </select>
          <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} className="glass-input rounded-xl px-3 py-2 text-xs md:col-span-2">
            <option value="">All Categories</option>
            {["Images", "Excel", "PDF", "PowerPoint", "Voice / Audio", "Text", "Video", "Archives", "Other / Unknown"].map(
              (cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              )
            )}
          </select>
        </div>
      </GlassCard>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-3">
          {evidence.map((ev) => (
            <GlassCard key={ev.id} onClick={() => handlePreview(ev)}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-heading text-xs font-bold text-[#DC143C]">{ev.evidence_uid}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#59434D]/30">{ev.category}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full border border-[#59434D]/50">{ev.integrity_status}</span>
                    {ev.suspicious_flag && (
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#DC143C]/25 border border-[#DC143C] flex items-center gap-1">
                        <ShieldAlert className="h-3 w-3" /> Flagged
                      </span>
                    )}
                  </div>
                  <h3 className="font-heading text-sm font-bold mt-1">{ev.original_filename}</h3>
                  <p className="text-[11px] text-[#B59CA6]">
                    Case: {ev.case_code} • Size: {(ev.file_size_bytes / 1024).toFixed(1)} KB • Investigator: {ev.investigator_name}
                  </p>
                  <p className="text-[10px] font-mono text-[#D4C8CE] mt-1 truncate max-w-xl">
                    SHA-256: {ev.sha256}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handlePreview(ev);
                    }}
                    className="btn-ash p-2 rounded-lg"
                    title="Inspect & Preview"
                  >
                    <Eye className="h-4 w-4 text-[#DC143C]" />
                  </button>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      downloadWithAuth(`/evidence/${ev.id}/download`, ev.original_filename).catch((err) =>
                        setMsg(err instanceof Error ? err.message : "Download failed.")
                      );
                    }}
                    className="btn-ash p-2 rounded-lg"
                    title="Download Working Copy"
                  >
                    <Download className="h-4 w-4 text-[#DC143C]" />
                  </button>
                </div>
              </div>
            </GlassCard>
          ))}
          {evidence.length === 0 && (
            <GlassCard hover={false}>
              <p className="text-xs text-[#B59CA6]">No evidence records match the current filters.</p>
            </GlassCard>
          )}
        </div>

        {/* Preview & Decryption Inspector */}
        <div>
          <GlassCard hover={false} className="sticky top-24 space-y-4">
            {selected ? (
              <>
                <div>
                  <span className="text-[10px] text-[#DC143C] font-bold">{selected.evidence_uid}</span>
                  <h3 className="font-heading text-sm font-bold">{selected.original_filename}</h3>
                  <p className="text-[11px] text-[#B59CA6] mt-1">
                    Signature: {selected.detected_signature} ({selected.mime_type})
                  </p>
                  {selected.suspicious_reason && (
                    <div className="mt-2 rounded-lg bg-[#DC143C]/20 border border-[#DC143C] p-2 text-[11px] text-red-200">
                      {selected.suspicious_reason}
                    </div>
                  )}
                </div>

                {previewImageUrl && (
                  <img
                    src={previewImageUrl}
                    alt={selected.original_filename}
                    className="rounded-xl border border-[#59434D]/50 max-h-56 w-full object-contain bg-black"
                  />
                )}
                {previewPdfUrl && (
                  <iframe
                    src={previewPdfUrl}
                    title={selected.original_filename}
                    className="rounded-xl border border-[#59434D]/50 w-full h-64 bg-white"
                  />
                )}
                {previewText && (
                  <pre className="rounded-xl bg-[#09090B] border border-[#59434D]/50 p-3 text-[11px] text-[#D4C8CE] max-h-56 overflow-auto whitespace-pre-wrap">
                    {previewText}
                  </pre>
                )}

                {selected.is_encrypted && (
                  <div className="border-t border-[#59434D]/35 pt-3 space-y-2">
                    <h4 className="font-heading text-xs font-bold flex items-center gap-1.5">
                      <LockOpen className="h-3.5 w-3.5 text-[#DC143C]" /> Decrypt AES-256-GCM Copy
                    </h4>
                    <select
                      value={decryptMode}
                      onChange={(e) => setDecryptMode(e.target.value as "password" | "recovery_key")}
                      className="glass-input w-full rounded-xl px-3 py-1.5 text-xs"
                    >
                      <option value="password">Master Password</option>
                      <option value="recovery_key">One-Time Recovery Key</option>
                    </select>
                    <input
                      type="password"
                      placeholder={decryptMode === "password" ? "Enter Master Password" : "Enter Recovery Key"}
                      value={decryptKey}
                      onChange={(e) => setDecryptKey(e.target.value)}
                      className="glass-input w-full rounded-xl px-3 py-2 text-xs"
                    />
                    <button onClick={handleDecryptDownload} className="btn-crimson w-full rounded-xl py-2 text-xs font-semibold">
                      Decrypt &amp; Download Original
                    </button>
                  </div>
                )}
                {msg && <p className="text-xs text-[#DC143C]">{msg}</p>}
              </>
            ) : (
              <p className="text-xs text-[#B59CA6]">Select an evidence artifact to preview safely or decrypt.</p>
            )}
          </GlassCard>
        </div>
      </div>
    </div>
  );
};
