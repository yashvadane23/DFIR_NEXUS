import React, { useEffect, useRef, useState } from "react";
import { Layers, Pause, Play, RefreshCw, UploadCloud } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest } from "../services/api";
import { useAuth } from "../contexts/AuthContext";

interface BulkMetrics {
  total: number;
  pending: number;
  processing: number;
  completed: number;
  failed: number;
  paused: number;
  percentage: number;
  speed_cases_per_min: number;
  eta_seconds: number | null;
}

interface QueueRow {
  id: number;
  batch_id: string;
  case_id: number;
  case_code: string;
  status: string;
  attempts: number;
  total_files: number;
  processed_files: number;
  error_message: string | null;
  created_at: string;
}

export const BulkProcessingPage: React.FC = () => {
  const { user } = useAuth();
  const canEdit = user?.role === "Administrator" || user?.role === "Investigator";

  const [metrics, setMetrics] = useState<BulkMetrics | null>(null);
  const [items, setItems] = useState<QueueRow[]>([]);
  const [files, setFiles] = useState<FileList | null>(null);
  const [mode, setMode] = useState("one_case_per_file");
  const [concurrency, setConcurrency] = useState(4);
  const [createZip, setCreateZip] = useState(false);
  const [batchCount, setBatchCount] = useState(25);
  const [statusMsg, setStatusMsg] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const bulkInputRef = useRef<HTMLInputElement | null>(null);

  const loadStatus = async () => {
    try {
      const res = await apiRequest<{ metrics: BulkMetrics; items: QueueRow[] }>("/bulk/status?limit=50");
      setMetrics(res.metrics);
      setItems(res.items);
    } catch {
      // ignore poll error
    }
  };

  useEffect(() => {
    loadStatus();
    const t = setInterval(loadStatus, 2500);
    return () => clearInterval(t);
  }, []);

  const handleBulkUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!files || files.length === 0) return;
    setSubmitting(true);
    setStatusMsg("");
    try {
      const fd = new FormData();
      Array.from(files).forEach((f) => fd.append("files", f));
      fd.append("mode", mode);
      fd.append("concurrency", String(concurrency));
      fd.append("create_zip", String(createZip));
      const res = await apiRequest<{ batch_id: string; total_queued: number; dispatch_mode: string }>("/bulk/upload", {
        method: "POST",
        body: fd,
      });
      setStatusMsg(`Batch ${res.batch_id} queued (${res.total_queued} cases) via ${res.dispatch_mode}.`);
      setFiles(null);
      if (bulkInputRef.current) bulkInputRef.current.value = "";
      await loadStatus();
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : "Bulk upload failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleHighVolumeManifest = async () => {
    setSubmitting(true);
    setStatusMsg("");
    try {
      const cases = Array.from({ length: batchCount }, (_, i) => ({
        title: `Bulk Automated Case #${i + 1}`,
        priority: i % 5 === 0 ? "High" : "Medium",
        filename: `artifact_${i + 1}.log`,
        content_text: `2026-12-01T10:00:00Z BULK_TRIAGE_EVENT case_index=${i + 1} status=CAPTURED`,
      }));
      const res = await apiRequest<{ batch_id: string; total_queued: number; dispatch_mode: string }>(
        "/bulk/submit-manifest",
        {
          method: "POST",
          body: JSON.stringify({ cases, concurrency, create_zip: createZip }),
        }
      );
      setStatusMsg(`Queued ${res.total_queued} cases in ${res.batch_id} (${res.dispatch_mode}).`);
      await loadStatus();
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : "Manifest submission failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const controlAction = async (endpoint: "pause" | "resume" | "retry-failed") => {
    try {
      const res = await apiRequest<Record<string, number>>(`/bulk/${endpoint}`, { method: "POST" });
      setStatusMsg(`Queue control '${endpoint}' executed: ${JSON.stringify(res)}`);
      await loadStatus();
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : "Queue control failed.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold">
          Bulk Case <span className="text-[#DC143C]">Automation Engine</span>
        </h1>
        <p className="text-xs text-[#B59CA6]">
          Ingest 1,000+ cases into parallel Celery/Redis forensic queues with automatic failure isolation and retry recovery
        </p>
      </div>

      {/* Live Metrics */}
      {metrics && (
        <GlassCard hover={false}>
          <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
            <div className="flex items-center gap-2">
              <Layers className="h-5 w-5 text-[#DC143C]" />
              <span className="font-heading text-sm font-bold">Global Processing Queue</span>
            </div>
            <div className="text-xs text-[#B59CA6] flex gap-4">
              <span>Speed: <strong className="text-white">{metrics.speed_cases_per_min} cases/min</strong></span>
              <span>ETA: <strong className="text-white">{metrics.eta_seconds !== null ? `${metrics.eta_seconds}s` : "Idle / Complete"}</strong></span>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 mb-4">
            {[
              ["Total Queued", metrics.total],
              ["Pending", metrics.pending],
              ["Processing", metrics.processing],
              ["Completed", metrics.completed],
              ["Failed", metrics.failed],
              ["Progress", `${metrics.percentage}%`],
            ].map(([label, val]) => (
              <div key={String(label)} className="rounded-xl bg-[#59434D]/15 border border-[#59434D]/40 p-3">
                <div className="text-[11px] text-[#B59CA6]">{label}</div>
                <div className="font-heading text-lg font-extrabold text-white">{val}</div>
              </div>
            ))}
          </div>

          <div className="h-2.5 rounded-full bg-[#09090B] overflow-hidden border border-[#59434D]/40">
            <div
              className="h-full bg-gradient-to-r from-[#59434D] to-[#DC143C] transition-all duration-300"
              style={{ width: `${metrics.percentage}%` }}
            />
          </div>

          {canEdit && (
            <div className="mt-4 flex flex-wrap gap-2">
              <button onClick={() => controlAction("pause")} className="btn-ash px-3.5 py-2 rounded-xl text-xs flex items-center gap-1.5">
                <Pause className="h-3.5 w-3.5 text-[#DC143C]" /> Pause Queue
              </button>
              <button onClick={() => controlAction("resume")} className="btn-ash px-3.5 py-2 rounded-xl text-xs flex items-center gap-1.5">
                <Play className="h-3.5 w-3.5 text-[#DC143C]" /> Resume Paused
              </button>
              <button onClick={() => controlAction("retry-failed")} className="btn-crimson px-3.5 py-2 rounded-xl text-xs flex items-center gap-1.5">
                <RefreshCw className="h-3.5 w-3.5" /> Retry Failed Cases
              </button>
            </div>
          )}
        </GlassCard>
      )}

      {statusMsg && (
        <div className="rounded-xl bg-[#59434D]/25 border border-[#DC143C]/60 px-4 py-2.5 text-xs text-white">
          {statusMsg}
        </div>
      )}

      {canEdit && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <GlassCard hover={false}>
            <h2 className="font-heading text-sm font-bold mb-3 flex items-center gap-2">
              <UploadCloud className="h-4 w-4 text-[#DC143C]" /> Multi-File / ZIP Batch Upload
            </h2>
            <form onSubmit={handleBulkUpload} className="space-y-3">
              <input
                ref={bulkInputRef}
                type="file"
                multiple
                required
                onChange={(e) => setFiles(e.target.files)}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs file:mr-3 file:rounded-lg file:border-0 file:bg-[#DC143C] file:px-3 file:py-1 file:text-xs file:text-white"
              />
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] text-[#B59CA6] mb-1">Grouping Mode</label>
                  <select value={mode} onChange={(e) => setMode(e.target.value)} className="glass-input w-full rounded-xl px-3 py-2 text-xs">
                    <option value="one_case_per_file">One Case Per File</option>
                    <option value="zip_folders">ZIP Folders (1 Folder = 1 Case)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] text-[#B59CA6] mb-1">Worker Concurrency</label>
                  <input
                    type="number"
                    min={1}
                    max={32}
                    value={concurrency}
                    onChange={(e) => setConcurrency(Number(e.target.value))}
                    className="glass-input w-full rounded-xl px-3 py-2 text-xs"
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 text-xs text-[#D4C8CE]">
                <input type="checkbox" checked={createZip} onChange={(e) => setCreateZip(e.target.checked)} className="accent-[#DC143C]" />
                Generate compressed ZIP archive per case
              </label>
              <button type="submit" disabled={submitting} className="btn-crimson w-full rounded-xl py-2.5 text-xs font-semibold">
                {submitting ? "Dispatching Batch..." : "Enqueue Bulk Cases"}
              </button>
            </form>
          </GlassCard>

          <GlassCard hover={false}>
            <h2 className="font-heading text-sm font-bold mb-2">High-Volume Batch Stress / Manifest Launcher</h2>
            <p className="text-xs text-[#B59CA6] mb-4">
              Submit up to 5,000 structured case manifests simultaneously to verify Celery/background throughput, hash-chaining, and certificate issuance.
            </p>
            <div className="flex items-center gap-3 mb-4">
              <div className="flex-1">
                <label className="block text-[11px] text-[#B59CA6] mb-1">Number of Cases (1 – 2000)</label>
                <input
                  type="number"
                  min={1}
                  max={2000}
                  value={batchCount}
                  onChange={(e) => setBatchCount(Number(e.target.value))}
                  className="glass-input w-full rounded-xl px-3 py-2 text-xs"
                />
              </div>
              <button
                type="button"
                disabled={submitting}
                onClick={handleHighVolumeManifest}
                className="btn-crimson mt-5 px-5 py-2.5 rounded-xl text-xs font-semibold"
              >
                Dispatch {batchCount} Cases
              </button>
            </div>
          </GlassCard>
        </div>
      )}

      {/* Queue Items Table */}
      <GlassCard hover={false}>
        <h2 className="font-heading text-sm font-bold mb-3">Recent Queue Jobs</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#59434D]/40 text-[#B59CA6]">
                <th className="py-2 pr-4">Batch ID</th>
                <th className="py-2 pr-4">Case Code</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2 pr-4">Files</th>
                <th className="py-2 pr-4">Attempts</th>
                <th className="py-2">Error</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#59434D]/20">
              {items.map((r) => (
                <tr key={r.id}>
                  <td className="py-2 pr-4 font-mono text-[11px]">{r.batch_id}</td>
                  <td className="py-2 pr-4 font-semibold text-[#DC143C]">{r.case_code}</td>
                  <td className="py-2 pr-4">{r.status}</td>
                  <td className="py-2 pr-4">{r.processed_files}/{r.total_files}</td>
                  <td className="py-2 pr-4">{r.attempts}</td>
                  <td className="py-2 text-red-300 truncate max-w-xs">{r.error_message || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </GlassCard>
    </div>
  );
};
