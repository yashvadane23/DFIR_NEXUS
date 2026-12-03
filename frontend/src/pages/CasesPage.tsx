import React, { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  AlertTriangle,
  Archive,
  CheckCircle,
  FileArchive,
  FolderPlus,
  Lock,
  RotateCcw,
  Upload,
} from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest, downloadWithAuth } from "../services/api";
import { CaseItem } from "../types";
import { useAuth } from "../contexts/AuthContext";

export const CasesPage: React.FC = () => {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const canEdit = user?.role === "Administrator" || user?.role === "Investigator";

  const [cases, setCases] = useState<CaseItem[]>([]);
  const [selectedCase, setSelectedCase] = useState<CaseItem | null>(null);
  const uploadInputRef = useRef<HTMLInputElement | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  // Create Case Form
  const [showCreate, setShowCreate] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newType, setNewType] = useState("Incident Response");
  const [newPriority, setNewPriority] = useState("High");
  const [newQuota, setNewQuota] = useState(500);
  const [enableEnc, setEnableEnc] = useState(false);
  const [encPassword, setEncPassword] = useState("");
  const [recoveryKeyBanner, setRecoveryKeyBanner] = useState<string | null>(null);

  // Evidence Upload inside Case
  const [uploadFiles, setUploadFiles] = useState<FileList | null>(null);
  const [uploadEncPassword, setUploadEncPassword] = useState("");
  const [createZip, setCreateZip] = useState(false);
  const [uploading, setUploading] = useState(false);

  const loadCases = async () => {
    try {
      const qs = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
      const res = await apiRequest<{ items: CaseItem[] }>(`/cases${qs}`);
      setCases(res.items);
      const highlightId = searchParams.get("highlight");
      if (highlightId) {
        const hit = res.items.find((c) => String(c.id) === highlightId);
        if (hit) setSelectedCase(hit);
      } else if (selectedCase) {
        const updated = res.items.find((c) => c.id === selectedCase.id);
        if (updated) setSelectedCase(updated);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load cases.");
    }
  };

  useEffect(() => {
    loadCases();
  }, [statusFilter]);

  const handleCreateCase = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");
    setRecoveryKeyBanner(null);
    try {
      const created = await apiRequest<CaseItem>("/cases", {
        method: "POST",
        body: JSON.stringify({
          title: newTitle,
          description: newDesc,
          incident_type: newType,
          priority: newPriority,
          quota_mb: Number(newQuota),
          enable_encryption: enableEnc,
          encryption_password: enableEnc ? encPassword : null,
        }),
      });
      if (created.one_time_recovery_key) {
        setRecoveryKeyBanner(created.one_time_recovery_key);
      }
      setMessage(`Case ${created.case_code} created successfully.`);
      setShowCreate(false);
      setNewTitle("");
      setNewDesc("");
      setEncPassword("");
      await loadCases();
      setSelectedCase(created);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create case.");
    }
  };

  const handleUploadEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCase || !uploadFiles || uploadFiles.length === 0) return;
    setUploading(true);
    setError("");
    setMessage("");
    try {
      const fd = new FormData();
      Array.from(uploadFiles).forEach((f) => fd.append("files", f));
      if (uploadEncPassword) fd.append("encryption_password", uploadEncPassword);
      fd.append("create_zip", String(createZip));

      const res = await apiRequest<{ uploaded_count: number }>(`/evidence/upload/${selectedCase.id}`, {
        method: "POST",
        body: fd,
      });
      setMessage(`Pipeline completed for ${res.uploaded_count} evidence file(s) in ${selectedCase.case_code}.`);
      setUploadFiles(null);
      if (uploadInputRef.current) uploadInputRef.current.value = "";
      setUploadEncPassword("");
      await loadCases();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Evidence upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleCaseAction = async (action: "complete" | "archive" | "restore" | "compress") => {
    if (!selectedCase) return;
    setError("");
    setMessage("");
    try {
      if (action === "compress") {
        const res = await apiRequest<{
          archive_filename: string;
          compression_ratio_percent: number;
          original_size_bytes: number;
          compressed_size_bytes: number;
        }>(`/cases/${selectedCase.id}/compress`, { method: "POST" });
        setMessage(
          `Created ZIP ${res.archive_filename} (${res.compression_ratio_percent}% compression). Downloading...`
        );
        await downloadWithAuth(`/cases/${selectedCase.id}/archives/${res.archive_filename}`, res.archive_filename);
      } else if (action === "complete") {
        const res = await apiRequest<{ certificate_uid: string }>(`/cases/${selectedCase.id}/complete`, { method: "POST" });
        setMessage(`Case completed and Certificate ${res.certificate_uid} automatically issued.`);
      } else {
        await apiRequest(`/cases/${selectedCase.id}/${action}`, { method: "POST" });
        setMessage(`Case ${selectedCase.case_code} ${action}d.`);
      }
      await loadCases();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : `Action '${action}' failed.`);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-bold">
            Case <span className="text-[#DC143C]">Management</span>
          </h1>
          <p className="text-xs text-[#B59CA6]">
            Manage isolated forensic investigations, 500 MB quotas, AES-256-GCM encryption, and single-click ingestion
          </p>
        </div>

        <div className="flex items-center gap-3">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="glass-input rounded-xl px-3 py-2 text-xs"
          >
            <option value="">All Statuses</option>
            <option value="Pending">Pending</option>
            <option value="Processing">Processing</option>
            <option value="Completed">Completed</option>
            <option value="Failed">Failed</option>
            <option value="Paused">Paused</option>
            <option value="Archived">Archived</option>
          </select>

          {canEdit && (
            <button
              onClick={() => setShowCreate((v) => !v)}
              className="btn-crimson px-4 py-2 rounded-xl text-xs font-semibold flex items-center gap-2"
            >
              <FolderPlus className="h-4 w-4" /> New Investigation Case
            </button>
          )}
        </div>
      </div>

      {recoveryKeyBanner && (
        <div className="rounded-2xl bg-[#DC143C]/20 border border-[#DC143C] p-4 text-xs">
          <div className="font-heading font-bold text-white mb-1 flex items-center gap-2">
            <Lock className="h-4 w-4 text-[#DC143C]" /> SAVE YOUR ONE-TIME AES-256 RECOVERY KEY
          </div>
          <p className="text-[#D4C8CE] mb-2">
            This recovery key is shown only once and can decrypt case evidence if the master password is lost:
          </p>
          <code className="block bg-[#09090B] border border-[#59434D] rounded-lg px-3 py-2 text-sm text-[#DC143C] font-mono select-all">
            {recoveryKeyBanner}
          </code>
        </div>
      )}

      {message && (
        <div className="rounded-xl bg-[#59434D]/25 border border-[#59434D] px-4 py-2.5 text-xs text-white">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-xl bg-[#DC143C]/20 border border-[#DC143C] px-4 py-2.5 text-xs text-red-200">
          {error}
        </div>
      )}

      {showCreate && (
        <GlassCard hover={false}>
          <h2 className="font-heading text-sm font-bold mb-4">Initialize Forensic Case</h2>
          <form onSubmit={handleCreateCase} className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-[#B59CA6] mb-1">Case Title</label>
              <input
                required
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
                placeholder="e.g. Finance Workstation Ransomware Triage"
              />
            </div>
            <div>
              <label className="block text-xs text-[#B59CA6] mb-1">Incident Type</label>
              <input
                value={newType}
                onChange={(e) => setNewType(e.target.value)}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs text-[#B59CA6] mb-1">Priority</label>
              <select
                value={newPriority}
                onChange={(e) => setNewPriority(e.target.value)}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
              >
                <option value="Low">Low</option>
                <option value="Medium">Medium</option>
                <option value="High">High</option>
                <option value="Critical">Critical</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-[#B59CA6] mb-1">Storage Quota (MB)</label>
              <input
                type="number"
                min={10}
                max={50000}
                value={newQuota}
                onChange={(e) => setNewQuota(Number(e.target.value))}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs text-[#B59CA6] mb-1">Investigation Scope / Description</label>
              <textarea
                rows={2}
                value={newDesc}
                onChange={(e) => setNewDesc(e.target.value)}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
              />
            </div>
            <div className="md:col-span-2 flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2 text-xs cursor-pointer">
                <input
                  type="checkbox"
                  checked={enableEnc}
                  onChange={(e) => setEnableEnc(e.target.checked)}
                  className="accent-[#DC143C]"
                />
                Enable AES-256-GCM Encrypted Evidence Vault (Argon2id)
              </label>
              {enableEnc && (
                <input
                  type="password"
                  required
                  minLength={8}
                  placeholder="Vault Master Password (min 8 chars)"
                  value={encPassword}
                  onChange={(e) => setEncPassword(e.target.value)}
                  className="glass-input rounded-xl px-3 py-2 text-xs w-72"
                />
              )}
            </div>
            <div className="md:col-span-2 flex justify-end gap-2">
              <button type="button" onClick={() => setShowCreate(false)} className="btn-ash px-4 py-2 rounded-xl text-xs">
                Cancel
              </button>
              <button type="submit" className="btn-crimson px-5 py-2 rounded-xl text-xs font-semibold">
                Create Case
              </button>
            </div>
          </form>
        </GlassCard>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Case List */}
        <div className="lg:col-span-2 space-y-3">
          {cases.length === 0 ? (
            <GlassCard hover={false}>
              <p className="text-xs text-[#B59CA6]">No cases created yet.</p>
            </GlassCard>
          ) : (
            cases.map((c) => {
              const pct = Math.min(100, Math.round((c.storage_used_mb / Math.max(1, c.quota_mb)) * 100));
              const isSelected = selectedCase?.id === c.id;
              return (
                <GlassCard
                  key={c.id}
                  onClick={() => setSelectedCase(c)}
                  className={isSelected ? "border-[#DC143C] shadow-[0_0_20px_rgba(220,20,60,0.2)]" : ""}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-heading text-xs font-bold text-[#DC143C]">{c.case_code}</span>
                        <span className="px-2 py-0.5 rounded-full text-[10px] bg-[#59434D]/30 border border-[#59434D]/60">
                          {c.status}
                        </span>
                        {c.encryption_enabled && (
                          <span className="px-2 py-0.5 rounded-full text-[10px] bg-[#DC143C]/20 border border-[#DC143C]/60 flex items-center gap-1">
                            <Lock className="h-2.5 w-2.5" /> AES-256
                          </span>
                        )}
                      </div>
                      <h3 className="font-heading text-sm font-bold text-white mt-1">{c.title}</h3>
                      <p className="text-[11px] text-[#B59CA6]">
                        Lead: {c.investigator_name} • Priority: {c.priority} • Files: {c.evidence_count}
                      </p>
                    </div>
                    <div className="text-right text-[11px]">
                      <div className="text-white font-semibold">
                        {c.storage_used_mb} / {c.quota_mb} MB
                      </div>
                      <div className="text-[#B59CA6]">{c.remaining_mb} MB remaining</div>
                    </div>
                  </div>
                  <div className="mt-3 h-1.5 rounded-full bg-[#09090B] overflow-hidden">
                    <div
                      className={`h-full ${c.quota_warning ? "bg-[#DC143C]" : "bg-[#59434D]"}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  {c.quota_warning && (
                    <div className="mt-2 flex items-center gap-1.5 text-[11px] text-[#DC143C]">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      Quota Warning: Case storage has reached or exceeded {c.quota_warning_mb} MB!
                    </div>
                  )}
                </GlassCard>
              );
            })
          )}
        </div>

        {/* Selected Case Action Panel */}
        <div>
          <GlassCard hover={false} className="sticky top-24 space-y-4">
            {selectedCase ? (
              <>
                <div>
                  <span className="text-[10px] uppercase tracking-wider text-[#DC143C] font-bold">
                    {selectedCase.case_code}
                  </span>
                  <h2 className="font-heading text-base font-bold text-white">{selectedCase.title}</h2>
                  <p className="text-xs text-[#B59CA6] mt-1">{selectedCase.description || "No description."}</p>
                </div>

                {canEdit && (
                  <form onSubmit={handleUploadEvidence} className="space-y-3 border-t border-[#59434D]/35 pt-4">
                    <h3 className="font-heading text-xs font-bold uppercase tracking-wider flex items-center gap-1.5">
                      <Upload className="h-3.5 w-3.5 text-[#DC143C]" /> Single-Click Evidence Ingestion
                    </h3>
                    <input
                      ref={uploadInputRef}
                      type="file"
                      multiple
                      required
                      onChange={(e) => setUploadFiles(e.target.files)}
                      className="glass-input w-full rounded-xl px-3 py-2 text-xs file:mr-3 file:rounded-lg file:border-0 file:bg-[#DC143C] file:px-3 file:py-1 file:text-xs file:text-white"
                    />
                    {selectedCase.encryption_enabled && (
                      <input
                        type="password"
                        required
                        placeholder="Case Vault Password (for AES-256 copy)"
                        value={uploadEncPassword}
                        onChange={(e) => setUploadEncPassword(e.target.value)}
                        className="glass-input w-full rounded-xl px-3 py-2 text-xs"
                      />
                    )}
                    <label className="flex items-center gap-2 text-xs text-[#D4C8CE]">
                      <input
                        type="checkbox"
                        checked={createZip}
                        onChange={(e) => setCreateZip(e.target.checked)}
                        className="accent-[#DC143C]"
                      />
                      Also create compressed ZIP working archive
                    </label>
                    <button
                      type="submit"
                      disabled={uploading || selectedCase.is_archived}
                      className="btn-crimson w-full rounded-xl py-2.5 text-xs font-semibold"
                    >
                      {uploading ? "Running 10-Step Pipeline..." : "Ingest & Process Evidence"}
                    </button>
                  </form>
                )}

                {canEdit && (
                  <div className="grid grid-cols-2 gap-2 border-t border-[#59434D]/35 pt-4">
                    <button
                      onClick={() => handleCaseAction("complete")}
                      className="btn-crimson rounded-xl py-2 px-3 text-xs font-semibold flex items-center justify-center gap-1.5"
                    >
                      <CheckCircle className="h-3.5 w-3.5" /> Complete Case
                    </button>
                    <button
                      onClick={() => handleCaseAction("compress")}
                      className="btn-ash rounded-xl py-2 px-3 text-xs font-semibold flex items-center justify-center gap-1.5"
                    >
                      <FileArchive className="h-3.5 w-3.5 text-[#DC143C]" /> Export ZIP
                    </button>
                    {!selectedCase.is_archived ? (
                      <button
                        onClick={() => handleCaseAction("archive")}
                        className="btn-ash col-span-2 rounded-xl py-2 px-3 text-xs font-semibold flex items-center justify-center gap-1.5"
                      >
                        <Archive className="h-3.5 w-3.5 text-[#DC143C]" /> Archive Case
                      </button>
                    ) : (
                      <button
                        onClick={() => handleCaseAction("restore")}
                        className="btn-ash col-span-2 rounded-xl py-2 px-3 text-xs font-semibold flex items-center justify-center gap-1.5"
                      >
                        <RotateCcw className="h-3.5 w-3.5 text-[#DC143C]" /> Restore Archived Case
                      </button>
                    )}
                  </div>
                )}
              </>
            ) : (
              <p className="text-xs text-[#B59CA6]">Select a case card to ingest evidence or manage lifecycle.</p>
            )}
          </GlassCard>
        </div>
      </div>
    </div>
  );
};
