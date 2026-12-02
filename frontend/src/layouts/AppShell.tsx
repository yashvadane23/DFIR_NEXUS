import React, { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Activity,
  Award,
  Bell,
  BookOpen,
  Clock,
  FileCheck2,
  FileSearch,
  FileSpreadsheet,
  FolderKanban,
  HardDrive,
  Layers,
  LayoutDashboard,
  Link2,
  LogOut,
  Menu,
  Search,
  Settings,
  Shield,
  Tag,
  Users,
  Wrench,
  X,
  KeyRound,
} from "lucide-react";
import { useAuth } from "../contexts/AuthContext";
import { apiRequest } from "../services/api";

export const NAV_ITEMS = [
  { to: "/", label: "Overview Dashboard", icon: LayoutDashboard },
  { to: "/cases", label: "Case Management", icon: FolderKanban },
  { to: "/bulk", label: "Bulk Case Processing", icon: Layers },
  { to: "/evidence", label: "Evidence Manager", icon: HardDrive },
  { to: "/categorization", label: "File Categorization", icon: Tag },
  { to: "/metadata", label: "Metadata & EXIF", icon: FileSearch },
  { to: "/hashing", label: "Hash Verification", icon: FileCheck2 },
  { to: "/timeline", label: "Timeline Reconstruction", icon: Clock },
  { to: "/custody", label: "Chain of Custody", icon: Link2 },
  { to: "/tools", label: "Forensic Tools", icon: Wrench },
  { to: "/reports", label: "Reports", icon: FileSpreadsheet },
  { to: "/certificates", label: "Case Certificates", icon: Award },
  { to: "/learning", label: "Learn & Simulation", icon: BookOpen },
  { to: "/monitoring", label: "System Monitoring", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
  { to: "/users", label: "User Management", icon: Users },
];

interface SearchResults {
  cases: Array<{ id: number; case_code: string; title: string; status: string }>;
  evidence: Array<{ id: number; evidence_uid: string; filename: string; case_id: number; category: string }>;
  hashes: Array<{ evidence_id: number; sha256: string; md5: string }>;
  certificates: Array<{ certificate_uid: string; case_id: number; status: string }>;
  reports: Array<{ report_uid: string; case_id: number; format: string }>;
}

interface NotificationItem {
  id: number;
  action: string;
  username: string;
  resource_type: string;
  resource_id: string | null;
  status: string;
  timestamp_utc: string;
}

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<SearchResults | null>(null);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [profileOpen, setProfileOpen] = useState(false);
  const [pwdForm, setPwdForm] = useState({ current_password: "", new_password: "" });
  const [pwdMsg, setPwdMsg] = useState("");

  useEffect(() => {
    const trimmed = searchQuery.trim();
    if (trimmed.length < 2) {
      setSearchResults(null);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const res = await apiRequest<SearchResults>(`/dashboard/search?q=${encodeURIComponent(trimmed)}`);
        setSearchResults(res);
      } catch {
        setSearchResults(null);
      }
    }, 260);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const loadNotifications = async () => {
    try {
      const res = await apiRequest<{ recent_notifications: NotificationItem[] }>("/dashboard/summary");
      setNotifications(res.recent_notifications || []);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadNotifications();
  }, []);

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdMsg("");
    try {
      await apiRequest("/auth/change-password", {
        method: "POST",
        body: JSON.stringify(pwdForm),
      });
      setPwdMsg("Password updated successfully.");
      setPwdForm({ current_password: "", new_password: "" });
    } catch (err: unknown) {
      setPwdMsg(err instanceof Error ? err.message : "Failed to update password.");
    }
  };

  return (
    <div className="relative min-h-screen flex text-white">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/70 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed lg:sticky top-0 left-0 z-40 h-screen w-68 shrink-0 flex flex-col glass-panel border-r border-[#59434D]/40 rounded-none bg-[#09090B]/85 transition-transform duration-200 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
        style={{ width: "268px" }}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#59434D]/35">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-[#DC143C]/20 border border-[#DC143C]/70 flex items-center justify-center shadow-[0_0_20px_rgba(220,20,60,0.3)]">
              <Shield className="h-5 w-5 text-[#DC143C]" />
            </div>
            <div>
              <span className="font-heading text-base font-extrabold tracking-wider text-white">
                DFIR-<span className="text-[#DC143C]">NEXUS</span>
              </span>
              <p className="text-[10px] uppercase tracking-[0.18em] text-[#B59CA6]">Forensic Command</p>
            </div>
          </div>
          <button
            className="lg:hidden text-[#B59CA6] hover:text-white"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-medium transition-all ${
                    isActive
                      ? "bg-[#DC143C]/20 text-white border border-[#DC143C]/65 shadow-[0_0_16px_rgba(220,20,60,0.2)]"
                      : "text-[#D4C8CE] hover:text-white hover:bg-[#59434D]/20 border border-transparent"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0 text-[#DC143C]" />
                <span className="truncate">{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="p-3 border-t border-[#59434D]/35 text-[11px] text-[#B59CA6]">
          <div className="flex items-center justify-between px-2 py-1">
            <span>Evidence Integrity</span>
            <span className="text-[#DC143C] font-semibold">SHA-256 / AES-256</span>
          </div>
        </div>
      </aside>

      {/* Main Column */}
      <div className="relative z-10 flex-1 flex flex-col min-w-0">
        {/* Topbar */}
        <header className="sticky top-0 z-20 glass-panel rounded-none border-b border-[#59434D]/35 bg-[#09090B]/75 px-4 lg:px-7 py-3 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 flex-1 max-w-xl relative">
            <button
              className="lg:hidden btn-ash p-2 rounded-lg"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>

            <div className="relative flex-1">
              <Search className="h-4 w-4 text-[#B59CA6] absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Global search: Case ID, filename, SHA-256, MD5, Certificate ID..."
                className="glass-input w-full rounded-xl pl-10 pr-8 py-2 text-xs"
              />
              {searchQuery && (
                <button
                  onClick={() => {
                    setSearchQuery("");
                    setSearchResults(null);
                  }}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#B59CA6] hover:text-white"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}

              {searchResults && (
                <div className="absolute left-0 right-0 mt-2 glass-panel bg-[#09090B]/95 rounded-xl p-3 max-h-80 overflow-y-auto z-50 space-y-2 border border-[#DC143C]/45">
                  {searchResults.cases.length === 0 &&
                  searchResults.evidence.length === 0 &&
                  searchResults.certificates.length === 0 &&
                  searchResults.hashes.length === 0 ? (
                    <p className="text-xs text-[#B59CA6] px-2 py-1">No matching forensic records found.</p>
                  ) : (
                    <>
                      {searchResults.cases.map((c) => (
                        <button
                          key={`c-${c.id}`}
                          onClick={() => {
                            setSearchResults(null);
                            setSearchQuery("");
                            navigate(`/cases?highlight=${c.id}`);
                          }}
                          className="w-full text-left px-3 py-2 rounded-lg hover:bg-[#DC143C]/15 text-xs flex justify-between"
                        >
                          <span>
                            <strong className="text-[#DC143C]">{c.case_code}</strong> — {c.title}
                          </span>
                          <span className="text-[#B59CA6]">{c.status}</span>
                        </button>
                      ))}
                      {searchResults.evidence.map((e) => (
                        <button
                          key={`e-${e.id}`}
                          onClick={() => {
                            setSearchResults(null);
                            setSearchQuery("");
                            navigate(`/evidence?search=${encodeURIComponent(e.evidence_uid)}`);
                          }}
                          className="w-full text-left px-3 py-2 rounded-lg hover:bg-[#DC143C]/15 text-xs flex justify-between"
                        >
                          <span>
                            <strong className="text-white">{e.filename || e.evidence_uid}</strong> ({e.evidence_uid})
                          </span>
                          <span className="text-[#B59CA6]">{e.category}</span>
                        </button>
                      ))}
                      {searchResults.certificates.map((cert) => (
                        <button
                          key={`cert-${cert.certificate_uid}`}
                          onClick={() => {
                            setSearchResults(null);
                            setSearchQuery("");
                            navigate(`/certificates?verify=${cert.certificate_uid}`);
                          }}
                          className="w-full text-left px-3 py-2 rounded-lg hover:bg-[#DC143C]/15 text-xs flex justify-between"
                        >
                          <span className="text-[#DC143C] font-semibold">{cert.certificate_uid}</span>
                          <span className="text-[#B59CA6]">{cert.status}</span>
                        </button>
                      ))}
                    </>
                  )}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3 relative">
            {/* Notifications */}
            <div className="relative">
              <button
                onClick={() => {
                  setNotifOpen((v) => !v);
                  loadNotifications();
                }}
                className="btn-ash p-2 rounded-xl relative"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4 text-[#DC143C]" />
                {notifications.length > 0 && (
                  <span className="absolute -top-1 -right-1 h-2.5 w-2.5 rounded-full bg-[#DC143C]" />
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 glass-panel bg-[#09090B]/95 rounded-xl p-3 z-50 border border-[#59434D]/60">
                  <div className="flex items-center justify-between pb-2 mb-2 border-b border-[#59434D]/35">
                    <span className="font-heading text-xs font-semibold uppercase tracking-wider">
                      Recent Audit Events
                    </span>
                    <button onClick={() => setNotifOpen(false)} className="text-[#B59CA6] hover:text-white">
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="space-y-2 max-h-64 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <p className="text-xs text-[#B59CA6]">No recent notifications.</p>
                    ) : (
                      notifications.map((n) => (
                        <div key={n.id} className="rounded-lg bg-[#59434D]/15 p-2 text-[11px]">
                          <div className="flex justify-between font-semibold text-white">
                            <span className="text-[#DC143C]">{n.action}</span>
                            <span className="text-[#B59CA6]">{n.username}</span>
                          </div>
                          <div className="text-[#D4C8CE] mt-0.5">
                            {n.resource_type} {n.resource_id || ""}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* User Profile */}
            <button
              onClick={() => setProfileOpen(true)}
              className="flex items-center gap-2.5 glass-panel px-3 py-1.5 rounded-xl hover:border-[#DC143C]/60 text-left"
            >
              <div className="h-7 w-7 rounded-lg bg-[#DC143C]/25 border border-[#DC143C]/70 flex items-center justify-center font-heading text-xs font-bold text-[#DC143C]">
                {user?.full_name?.charAt(0)?.toUpperCase() || "U"}
              </div>
              <div className="hidden sm:block leading-tight">
                <div className="text-xs font-semibold text-white">{user?.full_name}</div>
                <div className="text-[10px] text-[#DC143C] font-medium uppercase tracking-wider">
                  {user?.role}
                </div>
              </div>
            </button>

            <button
              onClick={logout}
              className="btn-ash px-3 py-2 rounded-xl text-xs flex items-center gap-1.5"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5 text-[#DC143C]" />
              <span className="hidden md:inline">Logout</span>
            </button>
          </div>
        </header>

        {/* Main View */}
        <main className="flex-1 p-4 lg:p-7 max-w-[1600px] w-full mx-auto">
          {children}
        </main>
      </div>

      {/* Profile & Password Modal */}
      {profileOpen && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel bg-[#09090B]/95 rounded-2xl p-6 w-full max-w-md border border-[#59434D]/60 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-heading text-base font-bold flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-[#DC143C]" /> Investigator Profile
              </h3>
              <button onClick={() => setProfileOpen(false)} className="text-[#B59CA6] hover:text-white">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="rounded-xl bg-[#59434D]/15 p-3 text-xs space-y-1">
              <div><span className="text-[#B59CA6]">Name:</span> {user?.full_name}</div>
              <div><span className="text-[#B59CA6]">Username:</span> {user?.username}</div>
              <div><span className="text-[#B59CA6]">Email:</span> {user?.email}</div>
              <div><span className="text-[#B59CA6]">Role:</span> <span className="text-[#DC143C] font-semibold">{user?.role}</span></div>
            </div>

            <form onSubmit={handlePasswordChange} className="space-y-3">
              <h4 className="font-heading text-xs uppercase tracking-wider text-[#B59CA6]">Change Password</h4>
              <input
                type="password"
                required
                placeholder="Current password"
                value={pwdForm.current_password}
                onChange={(e) => setPwdForm((p) => ({ ...p, current_password: e.target.value }))}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="New password (min 8 chars)"
                value={pwdForm.new_password}
                onChange={(e) => setPwdForm((p) => ({ ...p, new_password: e.target.value }))}
                className="glass-input w-full rounded-xl px-3 py-2 text-xs"
              />
              {pwdMsg && <p className="text-xs text-[#DC143C]">{pwdMsg}</p>}
              <button type="submit" className="btn-crimson w-full rounded-xl py-2 text-xs font-semibold">
                Update Password
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
