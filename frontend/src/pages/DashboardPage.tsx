import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Archive,
  CheckCircle2,
  Cpu,
  FileCheck,
  FolderKanban,
  HardDrive,
  Loader2,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { GlassCard } from "../components/GlassCard";
import { WriteBlockerIndicator } from "../components/WriteBlockerIndicator";
import { apiRequest } from "../services/api";
import { SystemTelemetry } from "../types";

interface DashboardSummary {
  widgets: {
    total_cases: number;
    active_cases: number;
    pending_cases: number;
    processing_cases: number;
    completed_cases: number;
    failed_cases: number;
    archived_cases: number;
    total_files_analyzed: number;
    integrity_verified_files: number;
    suspicious_content_flagged: number;
  };
  categories: Array<{ category: string; count: number }>;
  status_breakdown: Array<{ status: string; count: number }>;
  recent_notifications: Array<{
    id: number;
    action: string;
    username: string;
    resource_type: string;
    resource_id: string | null;
    timestamp_utc: string;
  }>;
}

export const DashboardPage: React.FC = () => {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [telemetry, setTelemetry] = useState<SystemTelemetry | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchAll = async () => {
    try {
      const [sumData, telData] = await Promise.all([
        apiRequest<DashboardSummary>("/dashboard/summary"),
        apiRequest<SystemTelemetry>("/dashboard/telemetry"),
      ]);
      setSummary(sumData);
      setTelemetry(telData);
    } catch {
      // ignore transient poll errors
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
    const timer = setInterval(fetchAll, 5000);
    return () => clearInterval(timer);
  }, []);

  if (loading && !summary) {
    return (
      <div className="flex items-center justify-center h-64 text-[#B59CA6] text-sm gap-2">
        <Loader2 className="h-5 w-5 animate-spin text-[#DC143C]" /> Loading DFIR-NEXUS Command Center...
      </div>
    );
  }

  const w = summary?.widgets;

  const kpiCards = [
    { label: "Total Cases", value: w?.total_cases ?? 0, icon: FolderKanban },
    { label: "Active Cases", value: w?.active_cases ?? 0, icon: Activity },
    { label: "Pending Cases", value: w?.pending_cases ?? 0, icon: Loader2 },
    { label: "Processing Cases", value: w?.processing_cases ?? 0, icon: Cpu },
    { label: "Completed Cases", value: w?.completed_cases ?? 0, icon: CheckCircle2 },
    { label: "Failed Cases", value: w?.failed_cases ?? 0, icon: XCircle },
    { label: "Total Files Analyzed", value: w?.total_files_analyzed ?? 0, icon: HardDrive },
    { label: "Integrity Verified Files", value: w?.integrity_verified_files ?? 0, icon: FileCheck },
    { label: "Suspicious Content Flagged", value: w?.suspicious_content_flagged ?? 0, icon: ShieldAlert },
    { label: "Archived Cases", value: w?.archived_cases ?? 0, icon: Archive },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="font-heading text-2xl font-bold text-white">
            SOC Forensic <span className="text-[#DC143C]">Overview</span>
          </h1>
          <p className="text-xs text-[#B59CA6]">
            Live operational metrics, evidence integrity counters, and host acquisition telemetry
          </p>
        </div>
        {telemetry && (
          <div className="max-w-md w-full">
            <WriteBlockerIndicator
              status={telemetry.write_blocker.status}
              label={telemetry.write_blocker.label}
              details={telemetry.write_blocker.details}
            />
          </div>
        )}
      </div>

      {/* 10 Required Dashboard KPI Widgets */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {kpiCards.map((item) => {
          const Icon = item.icon;
          return (
            <GlassCard key={item.label} className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium text-[#B59CA6] uppercase tracking-wider">
                  {item.label}
                </span>
                <Icon className="h-4 w-4 text-[#DC143C]" />
              </div>
              <div className="mt-2 font-heading text-2xl font-extrabold text-white">
                {item.value.toLocaleString()}
              </div>
            </GlassCard>
          );
        })}
      </div>

      {/* Live System Telemetry Strip */}
      {telemetry && (
        <GlassCard hover={false}>
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-heading text-sm font-bold uppercase tracking-wider text-white flex items-center gap-2">
              <Activity className="h-4 w-4 text-[#DC143C]" /> Live System Telemetry
            </h2>
            <span className="text-[11px] text-[#B59CA6]">{telemetry.platform}</span>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
            <div className="rounded-xl bg-[#59434D]/15 border border-[#59434D]/40 p-3">
              <div className="text-[11px] text-[#B59CA6]">CPU Usage</div>
              <div className="font-heading text-lg font-bold text-white">{telemetry.cpu_percent}%</div>
              <div className="mt-1.5 h-1.5 rounded-full bg-[#09090B] overflow-hidden">
                <div className="h-full bg-[#DC143C]" style={{ width: `${Math.min(100, telemetry.cpu_percent)}%` }} />
              </div>
            </div>
            <div className="rounded-xl bg-[#59434D]/15 border border-[#59434D]/40 p-3">
              <div className="text-[11px] text-[#B59CA6]">RAM Utilization</div>
              <div className="font-heading text-lg font-bold text-white">
                {telemetry.ram_percent}%{" "}
                <span className="text-[10px] font-normal text-[#B59CA6]">
                  ({telemetry.ram_used_gb}/{telemetry.ram_total_gb} GB)
                </span>
              </div>
              <div className="mt-1.5 h-1.5 rounded-full bg-[#09090B] overflow-hidden">
                <div className="h-full bg-[#DC143C]" style={{ width: `${Math.min(100, telemetry.ram_percent)}%` }} />
              </div>
            </div>
            <div className="rounded-xl bg-[#59434D]/15 border border-[#59434D]/40 p-3">
              <div className="text-[11px] text-[#B59CA6]">Disk Read Rate</div>
              <div className="font-heading text-lg font-bold text-white">{telemetry.disk_read_mb_s} MB/s</div>
            </div>
            <div className="rounded-xl bg-[#59434D]/15 border border-[#59434D]/40 p-3">
              <div className="text-[11px] text-[#B59CA6]">Disk Write Rate</div>
              <div className="font-heading text-lg font-bold text-white">{telemetry.disk_write_mb_s} MB/s</div>
            </div>
            <div className="rounded-xl bg-[#59434D]/15 border border-[#59434D]/40 p-3">
              <div className="text-[11px] text-[#B59CA6]">Storage Utilization</div>
              <div className="font-heading text-lg font-bold text-white">
                {telemetry.storage_percent}%{" "}
                <span className="text-[10px] font-normal text-[#B59CA6]">
                  ({telemetry.storage_used_gb}/{telemetry.storage_total_gb} GB)
                </span>
              </div>
              <div className="mt-1.5 h-1.5 rounded-full bg-[#09090B] overflow-hidden">
                <div className="h-full bg-[#59434D]" style={{ width: `${Math.min(100, telemetry.storage_percent)}%` }} />
              </div>
            </div>
          </div>
        </GlassCard>
      )}

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GlassCard hover={false}>
          <h2 className="font-heading text-sm font-bold uppercase tracking-wider mb-4">
            Case Pipeline Distribution
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={summary?.status_breakdown || []}>
                <CartesianGrid stroke="rgba(89, 67, 77, 0.25)" strokeDasharray="3 3" />
                <XAxis dataKey="status" stroke="#B59CA6" tick={{ fontSize: 11 }} />
                <YAxis stroke="#B59CA6" tick={{ fontSize: 11 }} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "rgba(9, 9, 11, 0.92)",
                    borderColor: "rgba(220, 20, 60, 0.6)",
                    borderRadius: "12px",
                    color: "#fff",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" fill="#DC143C" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </GlassCard>

        <GlassCard hover={false}>
          <h2 className="font-heading text-sm font-bold uppercase tracking-wider mb-4">
            Evidence File Categorization
          </h2>
          <div className="h-64">
            {summary && summary.categories.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={summary.categories}>
                  <CartesianGrid stroke="rgba(89, 67, 77, 0.25)" strokeDasharray="3 3" />
                  <XAxis dataKey="category" stroke="#B59CA6" tick={{ fontSize: 10 }} />
                  <YAxis stroke="#B59CA6" tick={{ fontSize: 11 }} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "rgba(9, 9, 11, 0.92)",
                      borderColor: "rgba(89, 67, 77, 0.7)",
                      borderRadius: "12px",
                      color: "#fff",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="count" fill="#59434D" stroke="#DC143C" strokeWidth={1} radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex flex-col items-center justify-center text-xs text-[#B59CA6] gap-2">
                <AlertTriangle className="h-6 w-6 text-[#59434D]" />
                No evidence files processed yet. Create a case or run Bulk Processing to populate metrics.
              </div>
            )}
          </div>
        </GlassCard>
      </div>
    </div>
  );
};
