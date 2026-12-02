import React, { useEffect, useState } from "react";
import { Folder, ShieldAlert, Tag } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest } from "../services/api";
import { EvidenceItem } from "../types";

const CATEGORIES = [
  "Images",
  "Excel",
  "PDF",
  "PowerPoint",
  "Voice / Audio",
  "Text",
  "Video",
  "Archives",
  "Other / Unknown",
];

export const CategorizationPage: React.FC = () => {
  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [activeCat, setActiveCat] = useState<string>("All");

  useEffect(() => {
    apiRequest<{ items: EvidenceItem[] }>("/evidence?limit=300").then((r) => setItems(r.items));
  }, []);

  const filtered = activeCat === "All" ? items : items.filter((e) => e.category === activeCat);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold">
          Automated File <span className="text-[#DC143C]">Categorization</span>
        </h1>
        <p className="text-xs text-[#B59CA6]">
          Magic-byte signature, OOXML inspection, MIME detection, and extension-mismatch masquerade flagging
        </p>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {CATEGORIES.map((cat) => {
          const count = items.filter((i) => i.category === cat).length;
          const flagged = items.filter((i) => i.category === cat && i.suspicious_flag).length;
          const selected = activeCat === cat;
          return (
            <GlassCard
              key={cat}
              onClick={() => setActiveCat(selected ? "All" : cat)}
              className={`p-4 ${selected ? "border-[#DC143C]" : ""}`}
            >
              <div className="flex items-center justify-between">
                <Folder className="h-4 w-4 text-[#DC143C]" />
                {flagged > 0 && (
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#DC143C]/25 text-red-200">
                    {flagged} flagged
                  </span>
                )}
              </div>
              <div className="mt-2 font-heading text-sm font-bold">{cat}</div>
              <div className="text-xs text-[#B59CA6]">{count} file(s)</div>
            </GlassCard>
          );
        })}
      </div>

      <GlassCard hover={false}>
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-heading text-sm font-bold flex items-center gap-2">
            <Tag className="h-4 w-4 text-[#DC143C]" /> Directory Classification Table ({activeCat})
          </h2>
          {activeCat !== "All" && (
            <button onClick={() => setActiveCat("All")} className="btn-ash px-3 py-1 rounded-lg text-xs">
              Show All
            </button>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#59434D]/40 text-[#B59CA6]">
                <th className="py-2 pr-4">Evidence UID</th>
                <th className="py-2 pr-4">Filename</th>
                <th className="py-2 pr-4">Category</th>
                <th className="py-2 pr-4">Detected Signature</th>
                <th className="py-2 pr-4">MIME Type</th>
                <th className="py-2">Validation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#59434D]/20">
              {filtered.map((ev) => (
                <tr key={ev.id}>
                  <td className="py-2 pr-4 font-mono text-[#DC143C]">{ev.evidence_uid}</td>
                  <td className="py-2 pr-4 font-semibold">{ev.original_filename}</td>
                  <td className="py-2 pr-4">{ev.category}</td>
                  <td className="py-2 pr-4 text-[#D4C8CE]">{ev.detected_signature}</td>
                  <td className="py-2 pr-4 font-mono text-[11px] text-[#B59CA6]">{ev.mime_type}</td>
                  <td className="py-2">
                    {ev.suspicious_flag ? (
                      <span className="inline-flex items-center gap-1 text-[#DC143C] font-semibold">
                        <ShieldAlert className="h-3.5 w-3.5" /> {ev.suspicious_reason || "Extension Mismatch"}
                      </span>
                    ) : (
                      <span className="text-[#D4C8CE]">Signature Validated</span>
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
