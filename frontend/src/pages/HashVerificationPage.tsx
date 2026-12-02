import React, { useEffect, useState } from "react";
import { CheckCircle2, FileCheck2, RefreshCw, ShieldAlert } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest, downloadWithAuth } from "../services/api";
import { EvidenceItem } from "../types";
import { useAuth } from "../contexts/AuthContext";

export const HashVerificationPage: React.FC = () => {
  const { user } = useAuth();
  const canVerify = user?.role !== "Viewer";

  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);
  const [verifyOutput, setVerifyOutput] = useState<Record<string, unknown> | null>(null);

  // Manual verifier
  const [manualFile, setManualFile] = useState<File | null>(null);
  const [expectedSha, setExpectedSha] = useState("");
  const [manualResult, setManualResult] = useState<Record<string, unknown> | null>(null);

  const loadEvidence = async () => {
    const res = await apiRequest<{ items: EvidenceItem[] }>("/evidence?limit=200");
    setEvidence(res.items);
  };

  useEffect(() => {
    loadEvidence();
  }, []);

  const handleVerifyItem = async (evId: number) => {
    const res = await apiRequest<Record<string, unknown>>(`/evidence/${evId}/verify-hash`, {
      method: "POST",
    });
    setVerifyOutput(res);
    await loadEvidence();
  };

  const handleManualVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    const fd = new FormData();
    if (manualFile) fd.append("file", manualFile);
    if (expectedSha.trim()) fd.append("expected_sha256", expectedSha.trim());
    const res = await apiRequest<Record<string, unknown>>("/evidence/verify-manual", {
      method: "POST",
      body: fd,
    });
    setManualResult(res);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-bold">
            Dual Hash &amp; <span className="text-[#DC143C]">Integrity Verification</span>
          </h1>
          <p className="text-xs text-[#B59CA6]">
            SHA-256 primary integrity attestation + legacy MD5 compatibility, Original vs Working copy comparison
          </p>
        </div>
        <button
          onClick={() => downloadWithAuth("/evidence/export-inventory", "dfir_nexus_hash_report.csv")}
          className="btn-ash px-4 py-2 rounded-xl text-xs font-semibold"
        >
          Export Hash Report CSV
        </button>
      </div>

      {/* Manual Hash Verifier */}
      <GlassCard hover={false}>
        <h2 className="font-heading text-sm font-bold mb-3 flex items-center gap-2">
          <FileCheck2 className="h-4 w-4 text-[#DC143C]" /> Manual Hash Calculator &amp; Registry Lookup
        </h2>
        <form onSubmit={handleManualVerify} className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
          <div>
            <label className="block text-[11px] text-[#B59CA6] mb-1">Optional File to Hash</label>
            <input
              type="file"
              onChange={(e) => setManualFile(e.target.files?.[0] || null)}
              className="glass-input w-full rounded-xl px-3 py-2 text-xs file:mr-2 file:rounded file:border-0 file:bg-[#DC143C] file:px-2 file:py-0.5 file:text-xs file:text-white"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[#B59CA6] mb-1">Expected SHA-256 Digest</label>
            <input
              value={expectedSha}
              onChange={(e) => setExpectedSha(e.target.value)}
              placeholder="64-hex SHA-256 hash..."
              className="glass-input w-full rounded-xl px-3 py-2 text-xs font-mono"
            />
          </div>
          <button type="submit" className="btn-crimson rounded-xl py-2.5 px-4 text-xs font-semibold">
            Compute &amp; Verify Hash
          </button>
        </form>
        {manualResult && (
          <pre className="mt-4 rounded-xl bg-[#09090B] border border-[#59434D]/50 p-3 text-[11px] text-[#D4C8CE] overflow-x-auto">
            {JSON.stringify(manualResult, null, 2)}
          </pre>
        )}
      </GlassCard>

      {verifyOutput && (
        <div className="rounded-2xl bg-[#59434D]/20 border border-[#DC143C]/60 p-4 text-xs space-y-1">
          <div className="font-heading font-bold flex items-center gap-2">
            {verifyOutput.verified ? (
              <CheckCircle2 className="h-4 w-4 text-green-400" />
            ) : (
              <ShieldAlert className="h-4 w-4 text-[#DC143C]" />
            )}
            Verification Result for {String(verifyOutput.evidence_uid)}: {String(verifyOutput.integrity_status)}
          </div>
          <div className="font-mono text-[11px]">Baseline SHA-256: {String(verifyOutput.baseline_sha256)}</div>
          <div className="font-mono text-[11px]">Copies Match: {String(verifyOutput.copies_match)}</div>
        </div>
      )}

      {/* Evidence Hash Table */}
      <GlassCard hover={false}>
        <h2 className="font-heading text-sm font-bold mb-3">Evidence Integrity Registry</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#59434D]/40 text-[#B59CA6]">
                <th className="py-2 pr-4">Evidence UID</th>
                <th className="py-2 pr-4">Filename</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2 pr-4">SHA-256 (Original)</th>
                <th className="py-2 pr-4">MD5</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#59434D]/20">
              {evidence.map((ev) => (
                <tr key={ev.id}>
                  <td className="py-2.5 pr-4 font-mono text-[#DC143C]">{ev.evidence_uid}</td>
                  <td className="py-2.5 pr-4 font-semibold">{ev.original_filename}</td>
                  <td className="py-2.5 pr-4">
                    <span className={ev.integrity_status === "Verified" ? "text-white font-semibold" : "text-[#DC143C] font-bold"}>
                      {ev.integrity_status}
                    </span>
                  </td>
                  <td className="py-2.5 pr-4 font-mono text-[11px]">{ev.sha256}</td>
                  <td className="py-2.5 pr-4 font-mono text-[11px]">{ev.md5}</td>
                  <td className="py-2.5">
                    {canVerify && (
                      <button
                        onClick={() => handleVerifyItem(ev.id)}
                        className="btn-ash px-3 py-1 rounded-lg text-[11px] inline-flex items-center gap-1"
                      >
                        <RefreshCw className="h-3 w-3 text-[#DC143C]" /> Re-Verify
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </GlassCard>
    </div>
  );
};
