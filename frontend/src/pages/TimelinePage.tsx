import React, { useEffect, useState } from "react";
import { AlertTriangle, Clock, Download } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest, downloadWithAuth } from "../services/api";
import { CaseItem } from "../types";

interface TimelineRow {
  id: number;
  event_type: string;
  macb_flag: string;
  timestamp_utc: string;
  timezone_assumption: string;
  source_filename: string;
  description: string;
  anomaly_flag: boolean;
  anomaly_reason: string | null;
}

export const TimelinePage: React.FC = () => {
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [caseId, setCaseId] = useState<string>("");
  const [macbFilter, setMacbFilter] = useState("");
  const [evidenceTypeFilter, setEvidenceTypeFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [events, setEvents] = useState<TimelineRow[]>([]);
  const [anomalyCount, setAnomalyCount] = useState(0);
  const [errMsg, setErrMsg] = useState("");

  useEffect(() => {
    apiRequest<{ items: CaseItem[] }>("/cases?limit=200")
      .then((r) => {
        setCases(r.items);
        if (r.items.length > 0) setCaseId(String(r.items[0].id));
      })
      .catch((err) => setErrMsg(err instanceof Error ? err.message : "Failed to load cases."));
  }, []);

  useEffect(() => {
    if (!caseId) return;
    setErrMsg("");
    const params = new URLSearchParams();
    if (macbFilter) params.set("macb_flag", macbFilter);
    if (evidenceTypeFilter) params.set("evidence_type", evidenceTypeFilter);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    const qs = params.toString() ? `?${params.toString()}` : "";
    apiRequest<{ events: TimelineRow[]; anomaly_count: number }>(`/timeline/case/${caseId}${qs}`)
      .then((r) => {
        setEvents(r.events);
        setAnomalyCount(r.anomaly_count);
      })
      .catch((err) => setErrMsg(err instanceof Error ? err.message : "Failed to load timeline."));
  }, [caseId, macbFilter, evidenceTypeFilter, dateFrom, dateTo]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-bold">
            MACB Timeline <span className="text-[#DC143C]">Reconstruction</span>
          </h1>
          <p className="text-xs text-[#B59CA6]">
            Chronological Modified, Accessed, Created, Birth (MACB) forensic timeline with timestomping anomaly detection
          </p>
        </div>
        {caseId && (
          <button
            onClick={() => downloadWithAuth(`/timeline/case/${caseId}/export`, `case_${caseId}_timeline.csv`)}
            className="btn-ash px-4 py-2 rounded-xl text-xs font-semibold flex items-center gap-2"
          >
            <Download className="h-4 w-4 text-[#DC143C]" /> Export Timeline CSV
          </button>
        )}
      </div>

      <GlassCard hover={false} className="p-4 flex flex-wrap items-center gap-4">
        <select value={caseId} onChange={(e) => setCaseId(e.target.value)} className="glass-input rounded-xl px-3 py-2 text-xs min-w-[260px]">
          {cases.map((c) => (
            <option key={c.id} value={String(c.id)}>
              {c.case_code} — {c.title}
            </option>
          ))}
        </select>

        <select value={macbFilter} onChange={(e) => setMacbFilter(e.target.value)} className="glass-input rounded-xl px-3 py-2 text-xs">
          <option value="">All MACB Flags</option>
          <option value="M">M — Modified</option>
          <option value="A">A — Accessed</option>
          <option value="C">C — Created</option>
          <option value="B">B — Birth</option>
          <option value="SYSTEM">SYSTEM — Ingestion</option>
        </select>

        <select value={evidenceTypeFilter} onChange={(e) => setEvidenceTypeFilter(e.target.value)} className="glass-input rounded-xl px-3 py-2 text-xs">
          <option value="">All Evidence Types</option>
          {["Images", "Excel", "PDF", "PowerPoint", "Voice / Audio", "Text", "Video", "Archives", "Other / Unknown"].map((cat) => (
            <option key={cat} value={cat}>{cat}</option>
          ))}
        </select>

        <input
          type="date"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          aria-label="Date from"
          className="glass-input rounded-xl px-3 py-2 text-xs"
        />
        <input
          type="date"
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
          aria-label="Date to"
          className="glass-input rounded-xl px-3 py-2 text-xs"
        />

        <div className="ml-auto text-xs flex items-center gap-3">
          <span>Events: <strong>{events.length}</strong></span>
          <span className={anomalyCount > 0 ? "text-[#DC143C] font-bold" : "text-[#B59CA6]"}>
            Anomalies: {anomalyCount}
          </span>
        </div>
      </GlassCard>

      {errMsg && (
        <div className="rounded-xl bg-[#DC143C]/20 border border-[#DC143C] px-4 py-2.5 text-xs text-red-200">
          {errMsg}
        </div>
      )}

      <GlassCard hover={false}>
        <div className="space-y-4">
          {events.length === 0 ? (
            <p className="text-xs text-[#B59CA6]">No timeline events recorded for this selection.</p>
          ) : (
            events.map((ev) => (
              <div
                key={ev.id}
                className={`relative pl-6 border-l-2 ${
                  ev.anomaly_flag ? "border-[#DC143C]" : "border-[#59434D]/60"
                }`}
              >
                <span
                  className={`absolute -left-[7px] top-1.5 h-3 w-3 rounded-full ${
                    ev.anomaly_flag ? "bg-[#DC143C] shadow-[0_0_8px_#DC143C]" : "bg-[#59434D]"
                  }`}
                />
                <div className="rounded-xl bg-[#59434D]/12 border border-[#59434D]/35 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[#DC143C] font-bold flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5" /> {ev.timestamp_utc}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-[#09090B] border border-[#59434D]/60 font-mono text-[10px]">
                        {ev.macb_flag}
                      </span>
                      <span className="text-[11px] text-[#B59CA6]">TZ: {ev.timezone_assumption}</span>
                    </div>
                    <span className="font-semibold text-white">{ev.source_filename}</span>
                  </div>
                  <p className="text-xs text-[#D4C8CE] mt-1">{ev.description}</p>
                  {ev.anomaly_flag && ev.anomaly_reason && (
                    <div className="mt-2 flex items-center gap-1.5 text-[11px] text-[#DC143C] font-semibold">
                      <AlertTriangle className="h-3.5 w-3.5" /> {ev.anomaly_reason}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </GlassCard>
    </div>
  );
};
