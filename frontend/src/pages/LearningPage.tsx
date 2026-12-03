import React, { useEffect, useState } from "react";
import { BookOpen, Download, FlaskConical, ShieldAlert } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest, downloadWithAuth } from "../services/api";

interface LearningModule {
  id: number;
  slug: string;
  title: string;
  category: string;
  difficulty: string;
  summary: string;
  content_markdown: string;
  workflow_steps: string[];
  reference_lab: string;
}

interface SampleItem {
  id: number;
  title: string;
  filename: string;
  category: string;
  description: string;
  is_corrupted_sample: boolean;
  expected_sha256: string;
  expected_md5: string;
  file_size_bytes: number;
}

export const LearningPage: React.FC = () => {
  const [modules, setModules] = useState<LearningModule[]>([]);
  const [samples, setSamples] = useState<SampleItem[]>([]);
  const [activeMod, setActiveMod] = useState<LearningModule | null>(null);
  const [practiceFile, setPracticeFile] = useState<File | null>(null);
  const [sandboxOut, setSandboxOut] = useState<Record<string, unknown> | null>(null);
  const [errMsg, setErrMsg] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest<{ items: LearningModule[] }>("/learning/modules"),
      apiRequest<{ items: SampleItem[] }>("/learning/samples"),
    ])
      .then(([mRes, sRes]) => {
        setModules(mRes.items);
        setSamples(sRes.items);
        if (mRes.items.length > 0) setActiveMod(mRes.items[0]);
      })
      .catch((err) => setErrMsg(err instanceof Error ? err.message : "Failed to load learning modules."));
  }, []);

  const handlePracticeAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!practiceFile) return;
    setErrMsg("");
    try {
      const fd = new FormData();
      fd.append("file", practiceFile);
      const res = await apiRequest<Record<string, unknown>>("/learning/practice/analyze", {
        method: "POST",
        body: fd,
      });
      setSandboxOut(res);
    } catch (err: unknown) {
      setErrMsg(err instanceof Error ? err.message : "Sandbox analysis failed.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold">
          Learn &amp; <span className="text-[#DC143C]">Forensic Simulation Sandbox</span>
        </h1>
        <p className="text-xs text-[#B59CA6]">
          8 Case Studies, Victim-to-Investigator SOPs, Zplus Cyber Technology lab practice workflows, and isolated training samples
        </p>
      </div>

      {errMsg && (
        <div className="rounded-xl bg-[#DC143C]/20 border border-[#DC143C] px-4 py-2.5 text-xs text-red-200">
          {errMsg}
        </div>
      )}

      {/* Case Studies & Guides */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-2 max-h-[540px] overflow-y-auto pr-1">
          {modules.map((m) => (
            <GlassCard
              key={m.id}
              onClick={() => setActiveMod(m)}
              className={`p-3.5 ${activeMod?.id === m.id ? "border-[#DC143C]" : ""}`}
            >
              <div className="flex items-center justify-between text-[10px]">
                <span className="text-[#DC143C] font-bold uppercase">{m.category.replace("_", " ")}</span>
                <span className="text-[#B59CA6]">{m.difficulty}</span>
              </div>
              <div className="font-heading text-xs font-bold mt-1">{m.title}</div>
            </GlassCard>
          ))}
        </div>

        <div className="lg:col-span-2">
          {activeMod && (
            <GlassCard hover={false} className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#59434D]/35 pb-3">
                <div>
                  <h2 className="font-heading text-base font-bold flex items-center gap-2">
                    <BookOpen className="h-4 w-4 text-[#DC143C]" /> {activeMod.title}
                  </h2>
                  <p className="text-[11px] text-[#B59CA6]">Reference: {activeMod.reference_lab}</p>
                </div>
                <span className="text-[10px] px-2.5 py-1 rounded-full bg-[#59434D]/25">{activeMod.difficulty}</span>
              </div>
              <p className="text-xs text-[#D4C8CE]">{activeMod.summary}</p>
              <pre className="whitespace-pre-wrap font-sans text-xs text-[#D4C8CE] bg-[#09090B]/60 rounded-xl p-4 border border-[#59434D]/35">
                {activeMod.content_markdown}
              </pre>
              <div>
                <h3 className="font-heading text-xs font-bold uppercase tracking-wider text-[#DC143C] mb-2">
                  Step-by-Step Forensic Workflow
                </h3>
                <ol className="space-y-1.5 text-xs text-[#D4C8CE] list-decimal list-inside">
                  {activeMod.workflow_steps.map((st, idx) => (
                    <li key={idx}>{st}</li>
                  ))}
                </ol>
              </div>
            </GlassCard>
          )}
        </div>
      </div>

      {/* Practice Sandbox + Downloadable Samples */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GlassCard hover={false} className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-heading text-sm font-bold flex items-center gap-2">
              <FlaskConical className="h-4 w-4 text-[#DC143C]" /> Isolated Practice Sandbox
            </h2>
            <span className="text-[10px] px-2 py-0.5 rounded bg-[#DC143C]/20 border border-[#DC143C]/60">
              Simulated Exercise Only
            </span>
          </div>
          <p className="text-xs text-[#B59CA6]">
            Upload any practice sample below to test hashing, signature classification, and metadata extraction without creating a production case.
          </p>
          <form onSubmit={handlePracticeAnalyze} className="flex gap-2">
            <input
              type="file"
              required
              onChange={(e) => setPracticeFile(e.target.files?.[0] || null)}
              className="glass-input flex-1 rounded-xl px-3 py-2 text-xs file:mr-2 file:rounded file:border-0 file:bg-[#DC143C] file:px-2 file:py-0.5 file:text-xs file:text-white"
            />
            <button type="submit" className="btn-crimson px-4 py-2 rounded-xl text-xs font-semibold">
              Analyze in Sandbox
            </button>
          </form>
          {sandboxOut && (
            <pre className="rounded-xl bg-[#09090B] border border-[#59434D]/50 p-3 text-[11px] text-[#D4C8CE] max-h-64 overflow-auto">
              {JSON.stringify(sandboxOut, null, 2)}
            </pre>
          )}
        </GlassCard>

        <GlassCard hover={false} className="space-y-3">
          <h2 className="font-heading text-sm font-bold">Downloadable Dummy &amp; Corrupted Sample Evidence</h2>
          <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
            {samples.map((s) => (
              <div key={s.id} className="rounded-xl bg-[#59434D]/15 border border-[#59434D]/40 p-3 flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-xs font-bold">
                    <span className="truncate">{s.title}</span>
                    {s.is_corrupted_sample && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#DC143C]/25 text-red-200 inline-flex items-center gap-1">
                        <ShieldAlert className="h-3 w-3" /> Corrupted Sample
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-[#B59CA6]">{s.description}</div>
                  <div className="text-[10px] font-mono text-[#D4C8CE] truncate">SHA-256: {s.expected_sha256}</div>
                </div>
                <button
                  onClick={() => downloadWithAuth(`/learning/samples/${s.id}/download`, s.filename)}
                  className="btn-ash p-2 rounded-lg shrink-0"
                  title="Download Sample"
                >
                  <Download className="h-4 w-4 text-[#DC143C]" />
                </button>
              </div>
            ))}
          </div>
        </GlassCard>
      </div>
    </div>
  );
};
