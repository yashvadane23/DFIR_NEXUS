import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Award, Ban, CheckCircle2, Download, QrCode } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest, downloadWithAuth } from "../services/api";
import { CaseItem } from "../types";
import { useAuth } from "../contexts/AuthContext";

interface CertItem {
  id: number;
  certificate_uid: string;
  case_id: number;
  case_code: string;
  case_title: string;
  report_uid: string | null;
  evidence_count: number;
  primary_sha256: string;
  qr_payload: string;
  status: string;
  revoked_reason: string | null;
  signer_name: string | null;
  issued_at: string;
}

export const CertificatesPage: React.FC = () => {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const isAdmin = user?.role === "Administrator";
  const canIssue = isAdmin || user?.role === "Investigator";

  const [certs, setCerts] = useState<CertItem[]>([]);
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState("");
  const [verifyQuery, setVerifyQuery] = useState(searchParams.get("verify") || "");
  const [verifyResult, setVerifyResult] = useState<Record<string, unknown> | null>(null);
  const [revokeReason, setRevokeReason] = useState("");
  const [revokingUid, setRevokingUid] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState("");

  const loadData = async () => {
    try {
      const [certRes, caseRes] = await Promise.all([
        apiRequest<{ items: CertItem[] }>("/certificates"),
        apiRequest<{ items: CaseItem[] }>("/cases?limit=200"),
      ]);
      setCerts(certRes.items);
      setCases(caseRes.items);
      if (!selectedCaseId && caseRes.items.length > 0) setSelectedCaseId(String(caseRes.items[0].id));
    } catch (err: unknown) {
      setErrMsg(err instanceof Error ? err.message : "Failed to load certificates.");
    }
  };

  const runVerification = async (query: string) => {
    if (!query.trim()) return;
    setErrMsg("");
    try {
      const res = await apiRequest<Record<string, unknown>>(`/certificates/verify/${encodeURIComponent(query.trim())}`);
      setVerifyResult(res);
    } catch (err: unknown) {
      setErrMsg(err instanceof Error ? err.message : "Certificate verification failed.");
    }
  };

  useEffect(() => {
    loadData();
    const initialVerify = searchParams.get("verify");
    if (initialVerify) {
      setVerifyQuery(initialVerify);
      runVerification(initialVerify);
    }
  }, [searchParams]);

  const handleIssue = async () => {
    if (!selectedCaseId) return;
    setErrMsg("");
    try {
      await apiRequest(`/certificates/generate/${selectedCaseId}`, { method: "POST" });
      await loadData();
    } catch (err: unknown) {
      setErrMsg(err instanceof Error ? err.message : "Failed to issue certificate.");
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    await runVerification(verifyQuery);
  };

  const handleRevoke = async (uid: string) => {
    if (!revokeReason.trim()) return;
    setErrMsg("");
    try {
      await apiRequest(`/certificates/${uid}/revoke`, {
        method: "POST",
        body: JSON.stringify({ reason: revokeReason }),
      });
      setRevokingUid(null);
      setRevokeReason("");
      await loadData();
    } catch (err: unknown) {
      setErrMsg(err instanceof Error ? err.message : "Failed to revoke certificate.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold">
          Case Verification <span className="text-[#DC143C]">Certificates</span>
        </h1>
        <p className="text-xs text-[#B59CA6]">
          Automatically issued upon case completion with QR verification, SHA-256 reference, and Ed25519 signature
        </p>
      </div>

      {errMsg && (
        <div className="rounded-xl bg-[#DC143C]/20 border border-[#DC143C] px-4 py-2.5 text-xs text-red-200">
          {errMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GlassCard hover={false}>
          <h2 className="font-heading text-sm font-bold mb-3 flex items-center gap-2">
            <QrCode className="h-4 w-4 text-[#DC143C]" /> Verify Certificate ID or QR Payload
          </h2>
          <form onSubmit={handleVerify} className="flex gap-2">
            <input
              value={verifyQuery}
              onChange={(e) => setVerifyQuery(e.target.value)}
              placeholder="Enter CERT-DFIR-... or paste QR payload"
              className="glass-input flex-1 rounded-xl px-3 py-2 text-xs"
            />
            <button type="submit" className="btn-crimson px-4 py-2 rounded-xl text-xs font-semibold">
              Verify
            </button>
          </form>
          {verifyResult && (
            <div className="mt-3 rounded-xl bg-[#09090B] border border-[#59434D]/60 p-3 text-xs space-y-1">
              {verifyResult.found ? (
                <>
                  <div className="font-bold flex items-center gap-1.5">
                    <CheckCircle2 className={`h-4 w-4 ${verifyResult.valid ? "text-green-400" : "text-[#DC143C]"}`} />
                    {String(verifyResult.certificate_uid)} — {String(verifyResult.status)} (Signature Valid: {String(verifyResult.signature_valid)})
                  </div>
                  <div>Case: {String(verifyResult.case_code)} | Files: {String(verifyResult.evidence_count)}</div>
                  <div className="font-mono text-[10px] truncate">SHA-256: {String(verifyResult.primary_sha256)}</div>
                  <p className="text-[10px] text-[#B59CA6]">{String(verifyResult.disclaimer)}</p>
                </>
              ) : (
                <div className="text-[#DC143C]">{String(verifyResult.message)}</div>
              )}
            </div>
          )}
        </GlassCard>

        {canIssue && (
          <GlassCard hover={false}>
            <h2 className="font-heading text-sm font-bold mb-3 flex items-center gap-2">
              <Award className="h-4 w-4 text-[#DC143C]" /> Issue Case Certificate
            </h2>
            <div className="flex gap-2">
              <select value={selectedCaseId} onChange={(e) => setSelectedCaseId(e.target.value)} className="glass-input flex-1 rounded-xl px-3 py-2 text-xs">
                {cases.map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.case_code} — {c.title} ({c.status})
                  </option>
                ))}
              </select>
              <button onClick={handleIssue} className="btn-crimson px-4 py-2 rounded-xl text-xs font-semibold">
                Issue PDF Certificate
              </button>
            </div>
          </GlassCard>
        )}
      </div>

      <div className="space-y-3">
        {certs.map((c) => (
          <GlassCard key={c.id} hover={false} className="p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-heading text-xs font-bold text-[#DC143C]">{c.certificate_uid}</span>
                  <span className={`text-[10px] px-2 py-0.5 rounded-full font-bold ${c.status === "Valid" ? "bg-[#59434D]/35 text-white" : "bg-[#DC143C]/25 text-red-200"}`}>
                    {c.status}
                  </span>
                  <span className="text-xs text-[#B59CA6]">{c.case_code} — {c.case_title}</span>
                </div>
                <div className="text-[11px] font-mono text-[#D4C8CE] mt-1">
                  Reference SHA-256: {c.primary_sha256}
                </div>
                <div className="text-[11px] text-[#B59CA6]">
                  Evidence Files: {c.evidence_count} • Report: {c.report_uid || "N/A"} • Issued: {c.issued_at}
                </div>
                {c.revoked_reason && (
                  <div className="text-xs text-[#DC143C] mt-1">Revoked Reason: {c.revoked_reason}</div>
                )}
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() =>
                    downloadWithAuth(`/certificates/${c.certificate_uid}/download`, `${c.certificate_uid}.pdf`).catch((err) =>
                      setErrMsg(err instanceof Error ? err.message : "Download failed.")
                    )
                  }
                  className="btn-crimson px-3 py-2 rounded-xl text-xs inline-flex items-center gap-1.5"
                >
                  <Download className="h-3.5 w-3.5" /> PDF Certificate
                </button>
                {isAdmin && c.status === "Valid" && (
                  <button
                    onClick={() => setRevokingUid(c.certificate_uid)}
                    className="btn-ash px-3 py-2 rounded-xl text-xs inline-flex items-center gap-1.5"
                  >
                    <Ban className="h-3.5 w-3.5 text-[#DC143C]" /> Revoke
                  </button>
                )}
              </div>
            </div>

            {revokingUid === c.certificate_uid && (
              <div className="flex gap-2 pt-2 border-t border-[#59434D]/35">
                <input
                  value={revokeReason}
                  onChange={(e) => setRevokeReason(e.target.value)}
                  placeholder="Enter mandatory revocation reason..."
                  className="glass-input flex-1 rounded-xl px-3 py-1.5 text-xs"
                />
                <button onClick={() => handleRevoke(c.certificate_uid)} className="btn-crimson px-3 py-1.5 rounded-xl text-xs">
                  Confirm Revoke
                </button>
                <button onClick={() => setRevokingUid(null)} className="btn-ash px-3 py-1.5 rounded-xl text-xs">
                  Cancel
                </button>
              </div>
            )}
          </GlassCard>
        ))}
      </div>
    </div>
  );
};
