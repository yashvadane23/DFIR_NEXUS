import React from "react";
import { ShieldAlert, ShieldCheck, ShieldQuestion } from "lucide-react";

interface WriteBlockerProps {
  status: "Green" | "Red" | "Unknown";
  label: string;
  details: string;
}

export const WriteBlockerIndicator: React.FC<WriteBlockerProps> = ({
  status,
  label,
  details,
}) => {
  const styles =
    status === "Green"
      ? {
          badge: "bg-green-950/50 border-green-500/60 text-green-300",
          dot: "bg-green-400 shadow-[0_0_8px_rgba(74,222,128,0.85)]",
          Icon: ShieldCheck,
        }
      : status === "Red"
      ? {
          badge: "bg-[#DC143C]/15 border-[#DC143C]/70 text-red-200",
          dot: "bg-[#DC143C] shadow-[0_0_8px_rgba(220,20,60,0.9)]",
          Icon: ShieldAlert,
        }
      : {
          badge: "bg-[#59434D]/25 border-[#59434D]/70 text-[#E2D6DC]",
          dot: "bg-[#59434D]",
          Icon: ShieldQuestion,
        };

  const Icon = styles.Icon;

  return (
    <div className={`rounded-xl border px-3.5 py-2.5 ${styles.badge}`}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className={`h-2.5 w-2.5 rounded-full ${styles.dot}`} />
          <Icon className="h-4 w-4 shrink-0" />
          <span className="font-heading text-xs font-semibold uppercase tracking-wider">
            Write-Blocker: {status}
          </span>
        </div>
        <span className="text-[11px] opacity-80">{label}</span>
      </div>
      <p className="mt-1 text-[11px] leading-relaxed opacity-80">{details}</p>
    </div>
  );
};
