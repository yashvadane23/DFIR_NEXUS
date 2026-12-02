import React, { useEffect, useState } from "react";
import { Shield, UserPlus, Users } from "lucide-react";
import { GlassCard } from "../components/GlassCard";
import { apiRequest } from "../services/api";
import { UserProfile } from "../types";
import { useAuth } from "../contexts/AuthContext";

interface AccessLogRow {
  id: number;
  username: string;
  action: string;
  status: string;
  ip_address: string | null;
  timestamp_utc: string;
}

export const UsersPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === "Administrator";

  const [users, setUsers] = useState<UserProfile[]>([]);
  const [roles, setRoles] = useState<Array<{ id: number; name: string; description: string }>>([]);
  const [accessLogs, setAccessLogs] = useState<AccessLogRow[]>([]);
  const [form, setForm] = useState({
    username: "",
    email: "",
    full_name: "",
    password: "",
    role_name: "Investigator",
  });
  const [msg, setMsg] = useState("");

  const loadAll = async () => {
    const rolesRes = await apiRequest<Array<{ id: number; name: string; description: string }>>("/users/roles");
    setRoles(rolesRes);
    if (isAdmin) {
      const [uRes, aRes] = await Promise.all([
        apiRequest<UserProfile[]>("/users"),
        apiRequest<AccessLogRow[]>("/users/access-history?limit=50"),
      ]);
      setUsers(uRes);
      setAccessLogs(aRes);
    }
  };

  useEffect(() => {
    loadAll();
  }, [isAdmin]);

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    try {
      await apiRequest("/users", {
        method: "POST",
        body: JSON.stringify(form),
      });
      setMsg(`User '${form.username}' created with role '${form.role_name}'.`);
      setForm({ username: "", email: "", full_name: "", password: "", role_name: "Investigator" });
      await loadAll();
    } catch (err: unknown) {
      setMsg(err instanceof Error ? err.message : "Failed to create user.");
    }
  };

  const toggleActive = async (target: UserProfile) => {
    await apiRequest(`/users/${target.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_active: !target.is_active }),
    });
    await loadAll();
  };

  const changeRole = async (target: UserProfile, role_name: string) => {
    await apiRequest(`/users/${target.id}`, {
      method: "PATCH",
      body: JSON.stringify({ role_name }),
    });
    await loadAll();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-heading text-2xl font-bold">
          User Management &amp; <span className="text-[#DC143C]">RBAC</span>
        </h1>
        <p className="text-xs text-[#B59CA6]">
          Role-Based Access Control (Administrator, Investigator, Analyst, Viewer) and authentication access history
        </p>
      </div>

      {/* Roles Reference */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {roles.map((r) => (
          <GlassCard key={r.id} hover={false} className="p-4">
            <div className="font-heading text-xs font-bold text-[#DC143C] flex items-center gap-1.5">
              <Shield className="h-3.5 w-3.5" /> {r.name}
            </div>
            <p className="text-[11px] text-[#D4C8CE] mt-1">{r.description}</p>
          </GlassCard>
        ))}
      </div>

      {!isAdmin ? (
        <GlassCard hover={false}>
          <p className="text-xs text-[#B59CA6]">
            Administrator privileges are required to provision accounts or inspect access history.
          </p>
        </GlassCard>
      ) : (
        <>
          <GlassCard hover={false}>
            <h2 className="font-heading text-sm font-bold mb-3 flex items-center gap-2">
              <UserPlus className="h-4 w-4 text-[#DC143C]" /> Provision New User
            </h2>
            <form onSubmit={handleCreateUser} className="grid grid-cols-1 md:grid-cols-5 gap-3">
              <input
                required
                placeholder="Username"
                value={form.username}
                onChange={(e) => setForm((p) => ({ ...p, username: e.target.value }))}
                className="glass-input rounded-xl px-3 py-2 text-xs"
              />
              <input
                required
                placeholder="Full Name"
                value={form.full_name}
                onChange={(e) => setForm((p) => ({ ...p, full_name: e.target.value }))}
                className="glass-input rounded-xl px-3 py-2 text-xs"
              />
              <input
                required
                type="email"
                placeholder="Email"
                value={form.email}
                onChange={(e) => setForm((p) => ({ ...p, email: e.target.value }))}
                className="glass-input rounded-xl px-3 py-2 text-xs"
              />
              <input
                required
                type="password"
                minLength={8}
                placeholder="Password (min 8)"
                value={form.password}
                onChange={(e) => setForm((p) => ({ ...p, password: e.target.value }))}
                className="glass-input rounded-xl px-3 py-2 text-xs"
              />
              <div className="flex gap-2">
                <select
                  value={form.role_name}
                  onChange={(e) => setForm((p) => ({ ...p, role_name: e.target.value }))}
                  className="glass-input flex-1 rounded-xl px-2 py-2 text-xs"
                >
                  {roles.map((r) => (
                    <option key={r.id} value={r.name}>{r.name}</option>
                  ))}
                </select>
                <button type="submit" className="btn-crimson px-4 py-2 rounded-xl text-xs font-semibold">
                  Add
                </button>
              </div>
            </form>
            {msg && <p className="mt-2 text-xs text-[#DC143C]">{msg}</p>}
          </GlassCard>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <GlassCard hover={false}>
              <h2 className="font-heading text-sm font-bold mb-3 flex items-center gap-2">
                <Users className="h-4 w-4 text-[#DC143C]" /> Registered Personnel
              </h2>
              <div className="space-y-2">
                {users.map((u) => (
                  <div key={u.id} className="rounded-xl bg-[#59434D]/15 border border-[#59434D]/40 p-3 flex items-center justify-between gap-2 text-xs">
                    <div>
                      <div className="font-bold text-white">{u.full_name} ({u.username})</div>
                      <div className="text-[11px] text-[#B59CA6]">{u.email}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <select
                        value={u.role}
                        onChange={(e) => changeRole(u, e.target.value)}
                        className="glass-input rounded-lg px-2 py-1 text-[11px]"
                      >
                        {roles.map((r) => (
                          <option key={r.id} value={r.name}>{r.name}</option>
                        ))}
                      </select>
                      <button onClick={() => toggleActive(u)} className="btn-ash px-2.5 py-1 rounded-lg text-[11px]">
                        {u.is_active ? "Active" : "Disabled"}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </GlassCard>

            <GlassCard hover={false}>
              <h2 className="font-heading text-sm font-bold mb-3">Authentication Access History</h2>
              <div className="space-y-2 max-h-80 overflow-y-auto">
                {accessLogs.map((a) => (
                  <div key={a.id} className="rounded-lg bg-[#09090B]/70 border border-[#59434D]/35 p-2.5 text-[11px] flex justify-between">
                    <div>
                      <span className="font-bold text-[#DC143C]">{a.action}</span> — {a.username} ({a.status})
                    </div>
                    <div className="text-[#B59CA6] font-mono">{a.timestamp_utc}</div>
                  </div>
                ))}
              </div>
            </GlassCard>
          </div>
        </>
      )}
    </div>
  );
};
