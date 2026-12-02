import React, { useEffect, useState } from "react";
import { Save, Settings } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest } from "../services/api";
import { useAuth } from "../contexts/AuthContext";

interface SettingRow {
  key: string;
  value: string;
  description: string | null;
}

export const SettingsPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === "Administrator";

  const [items, setItems] = useState<SettingRow[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");

  useEffect(() => {
    apiRequest<{ items: SettingRow[]; map: Record<string, string> }>("/settings").then((res) => {
      setItems(res.items);
      setValues(res.map);
    });
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    try {
      await apiRequest("/settings", {
        method: "PATCH",
        body: JSON.stringify({ settings: values }),
      });
      setMsg("Platform settings saved.");
    } catch (err: unknown) {
      setMsg(err instanceof Error ? err.message : "Failed to save settings.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold">
          Platform <span className="text-[#DC143C]">Settings</span>
        </h1>
        <p className="text-xs text-[#B59CA6]">
          Configure case storage quotas, warning thresholds, bulk worker concurrency, and forensic timezone assumptions
        </p>
      </div>

      <GlassCard hover={false}>
        <form onSubmit={handleSave} className="space-y-4">
          {items.map((item) => (
            <div key={item.key} className="grid grid-cols-1 md:grid-cols-2 gap-3 items-center border-b border-[#59434D]/25 pb-3">
              <div>
                <div className="font-heading text-xs font-bold text-white flex items-center gap-1.5">
                  <Settings className="h-3.5 w-3.5 text-[#DC143C]" /> {item.key}
                </div>
                <div className="text-[11px] text-[#B59CA6]">{item.description}</div>
              </div>
              <input
                disabled={!isAdmin}
                value={values[item.key] || ""}
                onChange={(e) => setValues((prev) => ({ ...prev, [item.key]: e.target.value }))}
                className="glass-input rounded-xl px-3 py-2 text-xs disabled:opacity-60"
              />
            </div>
          ))}

          {msg && <p className="text-xs text-[#DC143C]">{msg}</p>}

          {isAdmin ? (
            <button type="submit" className="btn-crimson px-5 py-2.5 rounded-xl text-xs font-semibold inline-flex items-center gap-2">
              <Save className="h-4 w-4" /> Save Configuration
            </button>
          ) : (
            <p className="text-xs text-[#B59CA6]">Administrator role required to modify global configuration.</p>
          )}
        </form>
      </GlassCard>
    </div>
  );
};
