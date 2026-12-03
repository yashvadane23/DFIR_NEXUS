import React, { useEffect, useState } from "react";
import { ExternalLink, Play, Terminal, Wrench } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest } from "../services/api";
import { EvidenceItem } from "../types";

interface ForensicTool {
  id: string;
  name: string;
  category: string;
  description: string;
  purpose: string;
  supported_types: string[];
  install_info: string;
  docs_url: string;
  installed: boolean;
  execution_status: string;
  resolved_path: string | null;
}

export const ForensicToolsPage: React.FC = () => {
  const [tools, setTools] = useState<ForensicTool[]>([]);
  const [evidence, setEvidence] = useState<EvidenceItem[]>([]);
  const [selectedEvidenceId, setSelectedEvidenceId] = useState<string>("");
  const [categoryFilter, setCategoryFilter] = useState("All");
  const [execResult, setExecResult] = useState<{ tool_id: string; executed: boolean; status: string; output: string } | null>(null);
  const [errMsg, setErrMsg] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest<{ items: ForensicTool[] }>("/tools"),
      apiRequest<{ items: EvidenceItem[] }>("/evidence?limit=100"),
    ])
      .then(([tRes, eRes]) => {
        setTools(tRes.items);
        setEvidence(eRes.items);
      })
      .catch((err) => setErrMsg(err instanceof Error ? err.message : "Failed to load forensic tools."));
  }, []);

  const categories = ["All", ...Array.from(new Set(tools.map((t) => t.category)))];
  const filtered = categoryFilter === "All" ? tools : tools.filter((t) => t.category === categoryFilter);

  const runTool = async (toolId: string) => {
    setErrMsg("");
    try {
      const res = await apiRequest<{ tool_id: string; executed: boolean; status: string; output: string }>(
        `/tools/${toolId}/execute`,
        {
          method: "POST",
          body: JSON.stringify({
            evidence_id: selectedEvidenceId ? Number(selectedEvidenceId) : null,
          }),
        }
      );
      setExecResult(res);
    } catch (err: unknown) {
      setErrMsg(err instanceof Error ? err.message : "Tool execution failed.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold">
          Categorized Forensic <span className="text-[#DC143C]">Tools Registry</span>
        </h1>
        <p className="text-xs text-[#B59CA6]">
          Live host binary verification across 12 forensic disciplines — only installed &amp; configured tools can execute (zero simulation)
        </p>
      </div>

      <GlassCard hover={false} className="p-4 flex flex-wrap items-center gap-3">
        <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} className="glass-input rounded-xl px-3 py-2 text-xs">
          {categories.map((cat) => (
            <option key={cat} value={cat}>{cat}</option>
          ))}
        </select>

        <select value={selectedEvidenceId} onChange={(e) => setSelectedEvidenceId(e.target.value)} className="glass-input rounded-xl px-3 py-2 text-xs min-w-[260px]">
          <option value="">Target Evidence (Optional Working Copy)</option>
          {evidence.map((e) => (
            <option key={e.id} value={String(e.id)}>
              {e.evidence_uid} — {e.original_filename}
            </option>
          ))}
        </select>
      </GlassCard>

      {errMsg && (
        <div className="rounded-xl bg-[#DC143C]/20 border border-[#DC143C] px-4 py-2.5 text-xs text-red-200">
          {errMsg}
        </div>
      )}

      {execResult && (
        <GlassCard hover={false} className="border-[#DC143C]/65">
          <div className="flex items-center justify-between mb-2">
            <span className="font-heading text-xs font-bold flex items-center gap-2">
              <Terminal className="h-4 w-4 text-[#DC143C]" /> Execution Output ({execResult.tool_id}) — {execResult.status}
            </span>
          </div>
          <pre className="rounded-xl bg-[#09090B] border border-[#59434D]/50 p-3 text-[11px] text-[#D4C8CE] whitespace-pre-wrap max-h-60 overflow-auto">
            {execResult.output}
          </pre>
        </GlassCard>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {filtered.map((tool) => (
          <GlassCard key={tool.id} className="flex flex-col justify-between space-y-3">
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full bg-[#59434D]/30 text-[#D4C8CE]">
                  {tool.category}
                </span>
                <span
                  className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                    tool.installed
                      ? "bg-[#DC143C]/20 border border-[#DC143C] text-white"
                      : "bg-[#59434D]/20 border border-[#59434D]/60 text-[#B59CA6]"
                  }`}
                >
                  {tool.execution_status}
                </span>
              </div>
              <h3 className="font-heading text-sm font-bold flex items-center gap-2">
                <Wrench className="h-4 w-4 text-[#DC143C]" /> {tool.name}
              </h3>
              <p className="text-xs text-[#D4C8CE]">{tool.description}</p>
              <div className="text-[11px] text-[#B59CA6]">
                <strong>Purpose:</strong> {tool.purpose}
              </div>
              <div className="text-[11px] text-[#B59CA6]">
                <strong>Supported:</strong> {tool.supported_types.join(", ")}
              </div>
              <div className="text-[10px] text-[#B59CA6] bg-[#09090B]/60 rounded-lg p-2 border border-[#59434D]/35">
                {tool.install_info}
              </div>
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-[#59434D]/30">
              <a
                href={tool.docs_url}
                target="_blank"
                rel="noreferrer"
                className="text-[11px] text-[#B59CA6] hover:text-white inline-flex items-center gap-1"
              >
                Docs <ExternalLink className="h-3 w-3" />
              </a>
              <button
                onClick={() => runTool(tool.id)}
                disabled={!tool.installed}
                className={tool.installed ? "btn-crimson px-3 py-1.5 rounded-lg text-xs font-semibold inline-flex items-center gap-1" : "btn-ash px-3 py-1.5 rounded-lg text-xs opacity-50 cursor-not-allowed"}
              >
                <Play className="h-3 w-3" /> {tool.installed ? "Execute" : "Unavailable"}
              </button>
            </div>
          </GlassCard>
        ))}
      </div>
    </div>
  );
};
