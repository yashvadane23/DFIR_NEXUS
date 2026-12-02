import React, { useEffect, useState } from "react";
import { Activity, Cpu, HardDrive } from "lucide-react";
import {
  Area,
  AreaChart,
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

interface TelemetryPoint {
  time: string;
  cpu: number;
  ram: number;
  read_mb: number;
  write_mb: number;
}

export const MonitoringPage: React.FC = () => {
  const [latest, setLatest] = useState<SystemTelemetry | null>(null);
  const [history, setHistory] = useState<TelemetryPoint[]>([]);

  useEffect(() => {
    const poll = async () => {
      try {
        const res = await apiRequest<SystemTelemetry>("/dashboard/telemetry");
        setLatest(res);
        setHistory((prev) => [
          ...prev.slice(-24),
          {
            time: new Date().toLocaleTimeString(),
            cpu: res.cpu_percent,
            ram: res.ram_percent,
            read_mb: res.disk_read_mb_s,
            write_mb: res.disk_write_mb_s,
          },
        ]);
      } catch {
        // ignore poll error
      }
    };
    poll();
    const t = setInterval(poll, 3000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold">
          System <span className="text-[#DC143C]">Monitoring &amp; Telemetry</span>
        </h1>
        <p className="text-xs text-[#B59CA6]">
          Real-time host CPU, RAM, Disk I/O throughput, storage capacity, and device-level write-blocker verification
        </p>
      </div>

      {latest && (
        <>
          <WriteBlockerIndicator
            status={latest.write_blocker.status}
            label={latest.write_blocker.label}
            details={latest.write_blocker.details}
          />

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <GlassCard>
              <div className="text-xs text-[#B59CA6] flex items-center gap-1.5">
                <Cpu className="h-4 w-4 text-[#DC143C]" /> CPU Utilization
              </div>
              <div className="font-heading text-2xl font-extrabold mt-2">{latest.cpu_percent}%</div>
            </GlassCard>
            <GlassCard>
              <div className="text-xs text-[#B59CA6] flex items-center gap-1.5">
                <Activity className="h-4 w-4 text-[#DC143C]" /> RAM Utilization
              </div>
              <div className="font-heading text-2xl font-extrabold mt-2">{latest.ram_percent}%</div>
              <div className="text-[11px] text-[#B59CA6]">{latest.ram_used_gb} / {latest.ram_total_gb} GB</div>
            </GlassCard>
            <GlassCard>
              <div className="text-xs text-[#B59CA6] flex items-center gap-1.5">
                <HardDrive className="h-4 w-4 text-[#DC143C]" /> Disk Read / Write
              </div>
              <div className="font-heading text-xl font-extrabold mt-2">
                {latest.disk_read_mb_s} / {latest.disk_write_mb_s} MB/s
              </div>
            </GlassCard>
            <GlassCard>
              <div className="text-xs text-[#B59CA6]">Storage Capacity</div>
              <div className="font-heading text-2xl font-extrabold mt-2">{latest.storage_percent}%</div>
              <div className="text-[11px] text-[#B59CA6]">{latest.storage_used_gb} / {latest.storage_total_gb} GB</div>
            </GlassCard>
          </div>
        </>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GlassCard hover={false}>
          <h2 className="font-heading text-sm font-bold mb-4">CPU &amp; RAM Utilization (%)</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={history}>
                <CartesianGrid stroke="rgba(89, 67, 77, 0.25)" strokeDasharray="3 3" />
                <XAxis dataKey="time" stroke="#B59CA6" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 100]} stroke="#B59CA6" tick={{ fontSize: 11 }} />
                <Tooltip contentStyle={{ backgroundColor: "#09090B", borderColor: "#DC143C", borderRadius: 10 }} />
                <Area type="monotone" dataKey="cpu" stroke="#DC143C" fill="rgba(220,20,60,0.25)" name="CPU %" />
                <Area type="monotone" dataKey="ram" stroke="#59434D" fill="rgba(89,67,77,0.3)" name="RAM %" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </GlassCard>

        <GlassCard hover={false}>
          <h2 className="font-heading text-sm font-bold mb-4">Disk Read / Write Throughput (MB/s)</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={history}>
                <CartesianGrid stroke="rgba(89, 67, 77, 0.25)" strokeDasharray="3 3" />
                <XAxis dataKey="time" stroke="#B59CA6" tick={{ fontSize: 10 }} />
                <YAxis stroke="#B59CA6" tick={{ fontSize: 11 }} />
                <Tooltip contentStyle={{ backgroundColor: "#09090B", borderColor: "#59434D", borderRadius: 10 }} />
                <Area type="monotone" dataKey="read_mb" stroke="#DC143C" fill="rgba(220,20,60,0.2)" name="Read MB/s" />
                <Area type="monotone" dataKey="write_mb" stroke="#59434D" fill="rgba(89,67,77,0.35)" name="Write MB/s" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </GlassCard>
      </div>
    </div>
  );
};
