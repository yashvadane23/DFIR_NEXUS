import React, { useEffect, useState } from "react";
import { CheckCircle2, Download, Link2, ShieldAlert } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest, downloadWithAuth } from "../services/api";
import { CaseItem } from "../types";
import { useAuth } from "../contexts/AuthContext";

interface CustodyRow {
  id: number;
  investigator_name: string;
  action: string;
  details: string;
  file_hash_sha256: string | null;
  timestamp_utc: string;
  previous_entry_hash: string;
  entry_hash: string;
}

interface AuditRow {
  id: number;
  username: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  status: string;
  timestamp_utc: string;
  record_hash: string;
}

export const ChainOfCustodyPage: React.FC = () => {
  const { user } = useAuth();
  const canSeeAudit = user?.role === "Administrator" || user?.role === "Investigator";

  const [cases, setCases] = useState<CaseItem[]>([]);
  const [caseId, setCaseId] = useState("");
  const [entries, setEntries] = useState<CustodyRow[]>([]);
  const [chainValid, setChainValid] = useState(true);
  const [tab, setTab] = useState<"custody" | "audit">("custody");
  const [auditLogs, setAuditLogs] = useState<AuditRow[]>([]);
  const [auditValid, setAuditValid] = useState(true);

  useEffect(() => {
    apiRequest<{ items: CaseItem[] }>("/cases?limit=200").then((r) => {
      setCases(r.items);
      if (r.items.length > 0) setCaseId(String(r.items[0].id));
    });
  }, []);

  useEffect(() => {
    if (!caseId) return;
    apiRequest<{ chain_valid: boolean; entries: CustodyRow[] }>(`/custody/case/${caseId}`).then((r) => {
      setChainValid(r.chain_valid);
      setEntries(r.entries);
    });
  }, [caseId]);

  useEffect(() => {
    if (tab === "audit" && canSeeAudit) {
      apiRequest<{ chain_valid: boolean; items: AuditRow[] }>("/custody/audit-logs?limit=100").then((r) => {
        setAuditValid(r.chain_valid);
        setAuditLogs(r.items);
      });
    }
  }, [tab, canSeeAudit]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-bold">
            Chain of <span className="text-[#DC143C]">Custody &amp; Audit Ledger</span>
          </h1>
          <p className="text-xs text-[#B59CA6]">
            Append-only, SHA-256 hash-chained evidence custody trail and tamper-evident platform audit records
          </p>
        </div>

        <div className="flex gap-2">
          <button
            onClick={() => setTab("custody")}
            className={`px-4 py-2 rounded-xl text-xs font-semibold ${tab === "custody" ? "btn-crimson" : "btn-ash"}`}
          >
            Case Custody Chain
          </button>
          {canSeeAudit && (
            <button
              onClick={() => setTab("audit")}
              className={`px-4 py-2 rounded-xl text-xs font-semibold ${tab === "audit" ? "btn-crimson" : "btn-ash"}`}
            >
              System Audit Chain
            </button>
          )}
        </div>
      </div>

      {tab === "custody" ? (
        <>
          <GlassCard hover={false} className="p-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <select value={caseId} onChange={(e) => setCaseId(e.target.value)} className="glass-input rounded-xl px-3 py-2 text-xs min-w-[260px]">
                {cases.map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.case_code} — {c.title}
                  </option>
                ))}
              </select>
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
                {chainValid ? (
                  <>
                    <CheckCircle2 className="h-4 w-4 text-green-400" /> Cryptographic Hash Chain Verified
                  </>
                ) : (
                  <>
                    <ShieldAlert className="h-4 w-4 text-[#DC143C]" /> Chain Integrity Broken
                  </>
                )}
              </span>
            </div>

            {caseId && (
              <button
                onClick={() => downloadWithAuth(`/custody/case/${caseId}/export`, `case_${caseId}_chain_of_custody.csv`)}
                className="btn-ash px-4 py-2 rounded-xl text-xs font-semibold flex items-center gap-2"
              >
                <Download className="h-4 w-4 text-[#DC143C]" /> Export Custody CSV
              </button>
            )}
          </GlassCard>

          <div className="space-y-3">
            {entries.map((c) => (
              <GlassCard key={c.id} hover={false} className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2">
                    <Link2 className="h-4 w-4 text-[#DC143C]" />
                    <span className="font-heading font-bold text-white">{c.action}</span>
                    <span className="text-[#B59CA6]">by {c.investigator_name}</span>
                  </div>
                  <span className="font-mono text-[11px] text-[#B59CA6]">{c.timestamp_utc}</span>
                </div>
                <p className="text-xs text-[#D4C8CE] mt-1.5">{c.details}</p>
                <div className="mt-2 grid grid-cols-1 md:grid-cols-2 gap-2 text-[10px] font-mono text-[#B59CA6]">
                  <div className="truncate">Prev Hash: {c.previous_entry_hash}</div>
                  <div className="truncate text-[#DC143C]">Entry Hash: {c.entry_hash}</div>
                </div>
              </GlassCard>
            ))}
          </div>
        </>
      ) : (
        <GlassCard hover={false}>
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-heading text-sm font-bold">Tamper-Evident Audit Ledger</h2>
            <span className="text-xs font-semibold">
              {auditValid ? "Audit Hash Chain Intact" : "Audit Hash Chain Mismatch Detected"}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#59434D]/40 text-[#B59CA6]">
                  <th className="py-2 pr-4">UTC Timestamp</th>
                  <th className="py-2 pr-4">User</th>
                  <th className="py-2 pr-4">Action</th>
                  <th className="py-2 pr-4">Resource</th>
                  <th className="py-2">Record SHA-256</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#59434D]/20">
                {auditLogs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-2 pr-4 font-mono text-[11px]">{l.timestamp_utc}</td>
                    <td className="py-2 pr-4">{l.username}</td>
                    <td className="py-2 pr-4 text-[#DC143C] font-semibold">{l.action}</td>
                    <td className="py-2 pr-4">{l.resource_type} {l.resource_id || ""}</td>
                    <td className="py-2 font-mono text-[10px] text-[#B59CA6]">{l.record_hash.slice(0, 28)}...</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </GlassCard>
      )}
    </div>
  );
};
