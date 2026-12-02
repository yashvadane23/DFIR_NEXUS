import React, { useEffect, useState } from "react";
import { CheckCircle2, Download, FileSpreadsheet, ShieldCheck } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest, downloadWithAuth } from "../services/api";
import { CaseItem } from "../types";
import { useAuth } from "../contexts/AuthContext";

interface ReportItem {
  id: number;
  report_uid: string;
  case_id: number;
  case_code: string;
  case_title: string;
  report_format: string;
  file_size_bytes: number;
  report_sha256: string;
  signature_uid: string | null;
  signer_name: string | null;
  signature_algorithm: string | null;
  certificate_serial: string | null;
  generated_at: string;
}

export const ReportsPage: React.FC = () => {
  const { user } = useAuth();
  const canGenerate = user?.role === "Administrator" || user?.role === "Investigator";

  const [cases, setCases] = useState<CaseItem[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [caseId, setCaseId] = useState("");
  const [format, setFormat] = useState<"pdf" | "docx" | "pptx" | "xlsx">("pdf");
  const [generating, setGenerating] = useState(false);
  const [verifyRes, setVerifyRes] = useState<Record<string, unknown> | null>(null);
  const [msg, setMsg] = useState("");

  const loadAll = async () => {
    const [cRes, rRes] = await Promise.all([
      apiRequest<{ items: CaseItem[] }>("/cases?limit=200"),
      apiRequest<{ items: ReportItem[] }>("/reports"),
    ]);
    setCases(cRes.items);
    setReports(rRes.items);
    if (!caseId && cRes.items.length > 0) setCaseId(String(cRes.items[0].id));
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!caseId) return;
    setGenerating(true);
    setMsg("");
    try {
      const res = await apiRequest<{ report_uid: string; report_format: string }>("/reports/generate", {
        method: "POST",
        body: JSON.stringify({ case_id: Number(caseId), report_format: format }),
      });
      setMsg(`Generated & cryptographically signed ${res.report_format.toUpperCase()} report ${res.report_uid}.`);
      await loadAll();
    } catch (err: unknown) {
      setMsg(err instanceof Error ? err.message : "Report generation failed.");
    } finally {
      setGenerating(false);
    }
  };

  const handleVerify = async (reportUid: string) => {
    const res = await apiRequest<Record<string, unknown>>(`/reports/${reportUid}/verify`);
    setVerifyRes(res);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold">
          Multi-Format <span className="text-[#DC143C]">Forensic Reports</span>
        </h1>
        <p className="text-xs text-[#B59CA6]">
          Export PDF, Word (.docx), PowerPoint (.pptx), and Excel (.xlsx) reports with Ed25519 + X.509 cryptographic signatures
        </p>
      </div>

      {canGenerate && (
        <GlassCard hover={false}>
          <form onSubmit={handleGenerate} className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
            <div>
              <label className="block text-[11px] text-[#B59CA6] mb-1">Target Investigation Case</label>
              <select value={caseId} onChange={(e) => setCaseId(e.target.value)} className="glass-input w-full rounded-xl px-3 py-2 text-xs">
                {cases.map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.case_code} — {c.title}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-[#B59CA6] mb-1">Export Format</label>
              <select value={format} onChange={(e) => setFormat(e.target.value as "pdf" | "docx" | "pptx" | "xlsx")} className="glass-input w-full rounded-xl px-3 py-2 text-xs">
                <option value="pdf">PDF Document (.pdf)</option>
                <option value="docx">Word Report (.docx)</option>
                <option value="pptx">Executive Deck (.pptx)</option>
                <option value="xlsx">Forensic Workbook (.xlsx)</option>
              </select>
            </div>
            <button type="submit" disabled={generating || !caseId} className="btn-crimson rounded-xl py-2.5 px-4 text-xs font-semibold flex items-center justify-center gap-2">
              <FileSpreadsheet className="h-4 w-4" />
              {generating ? "Generating & Signing..." : "Generate Signed Report"}
            </button>
          </form>
          {msg && <p className="mt-3 text-xs text-[#DC143C]">{msg}</p>}
        </GlassCard>
      )}

      {verifyRes && (
        <GlassCard hover={false} className="border-[#DC143C]">
          <div className="text-xs space-y-1">
            <div className="font-heading font-bold flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-green-400" />
              Report Verification ({String(verifyRes.report_uid)})
            </div>
            <div>Integrity SHA-256 Match: <strong>{String(verifyRes.integrity_valid)}</strong></div>
            <div>Ed25519 Cryptographic Signature Valid: <strong>{String(verifyRes.signature_valid)}</strong></div>
            <div>Signer: {String(verifyRes.signer_name)} | X.509 Cert Serial: {String(verifyRes.certificate_serial)}</div>
          </div>
        </GlassCard>
      )}

      <div className="space-y-3">
        {reports.map((r) => (
          <GlassCard key={r.id} hover={false} className="p-4 flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-heading text-xs font-bold text-[#DC143C]">{r.report_uid}</span>
                <span className="uppercase text-[10px] px-2 py-0.5 rounded bg-[#59434D]/30">{r.report_format}</span>
                <span className="text-[11px] text-[#B59CA6]">{r.case_code} — {r.case_title}</span>
              </div>
              <div className="text-[11px] font-mono text-[#D4C8CE] mt-1">
                SHA-256: {r.report_sha256}
              </div>
              <div className="text-[11px] text-[#B59CA6] mt-0.5">
                Signed by {r.signer_name || "N/A"} ({r.signature_algorithm || "Ed25519"}, Cert {r.certificate_serial}) • {(r.file_size_bytes / 1024).toFixed(1)} KB
              </div>
            </div>
            <div className="flex gap-2">
              <button onClick={() => handleVerify(r.report_uid)} className="btn-ash px-3 py-2 rounded-xl text-xs inline-flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-[#DC143C]" /> Verify Signature
              </button>
              <button
                onClick={() => downloadWithAuth(`/reports/${r.report_uid}/download`, `${r.report_uid}.${r.report_format}`)}
                className="btn-crimson px-3 py-2 rounded-xl text-xs inline-flex items-center gap-1.5"
              >
                <Download className="h-3.5 w-3.5" /> Download
              </button>
            </div>
          </GlassCard>
        ))}
      </div>
    </div>
  );
};
