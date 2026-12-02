import React, { useState } from "react";
import { Shield, Lock, UserPlus, LogIn, Award } from "lucide-react";
import { motion } from "framer-motion";
import { useAuth } from "../contexts/AuthContext";
import { apiRequest } from "../services/api";

export const AuthPage: React.FC = () => {
  const { needsBootstrap, login, bootstrapAdmin } = useAuth();
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Public certificate verification widget on login gateway
  const [certQuery, setCertQuery] = useState("");
  const [certResult, setCertResult] = useState<Record<string, unknown> | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      if (needsBootstrap) {
        await bootstrapAdmin({ username, email, full_name: fullName, password });
      } else {
        await login(username, password);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerifyCert = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!certQuery.trim()) return;
    try {
      const res = await apiRequest<Record<string, unknown>>(`/certificates/verify/${encodeURIComponent(certQuery.trim())}`);
      setCertResult(res);
    } catch (err: unknown) {
      setCertResult({ found: false, message: err instanceof Error ? err.message : "Lookup error" });
    }
  };

  return (
    <div className="relative z-10 min-h-screen flex flex-col lg:flex-row items-center justify-center gap-8 p-6">
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        className="glass-panel rounded-3xl p-8 w-full max-w-md border border-[#59434D]/50"
      >
        <div className="flex items-center gap-3 mb-6">
          <div className="h-12 w-12 rounded-2xl bg-[#DC143C]/20 border border-[#DC143C]/70 flex items-center justify-center shadow-[0_0_24px_rgba(220,20,60,0.35)]">
            <Shield className="h-6 w-6 text-[#DC143C]" />
          </div>
          <div>
            <h1 className="font-heading text-2xl font-extrabold tracking-wide text-white">
              DFIR-<span className="text-[#DC143C]">NEXUS</span>
            </h1>
            <p className="text-xs text-[#B59CA6]">Digital Forensics &amp; Incident Response Platform</p>
          </div>
        </div>

        <div className="mb-5 rounded-xl bg-[#59434D]/15 border border-[#59434D]/40 p-3 text-xs text-[#D4C8CE]">
          {needsBootstrap ? (
            <span className="flex items-center gap-2">
              <UserPlus className="h-4 w-4 text-[#DC143C] shrink-0" />
              First-time setup: Create your initial Administrator credentials (Argon2id protected).
            </span>
          ) : (
            <span className="flex items-center gap-2">
              <Lock className="h-4 w-4 text-[#DC143C] shrink-0" />
              Authorized Forensic Access — All sessions &amp; actions are hash-chain audited.
            </span>
          )}
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-[#B59CA6] mb-1">Username</label>
            <input
              type="text"
              required
              minLength={3}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="glass-input w-full rounded-xl px-3.5 py-2.5 text-sm"
              placeholder="lead_investigator"
            />
          </div>

          {needsBootstrap && (
            <>
              <div>
                <label className="block text-xs font-medium text-[#B59CA6] mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="glass-input w-full rounded-xl px-3.5 py-2.5 text-sm"
                  placeholder="Dr. Elena Vance"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#B59CA6] mb-1">Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="glass-input w-full rounded-xl px-3.5 py-2.5 text-sm"
                  placeholder="admin@dfir-nexus.org"
                />
              </div>
            </>
          )}

          <div>
            <label className="block text-xs font-medium text-[#B59CA6] mb-1">Password</label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="glass-input w-full rounded-xl px-3.5 py-2.5 text-sm"
              placeholder="••••••••••••"
            />
          </div>

          {error && (
            <div className="rounded-xl bg-[#DC143C]/20 border border-[#DC143C]/70 px-3 py-2 text-xs text-red-200">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="btn-crimson w-full rounded-xl py-3 text-sm font-heading font-semibold flex items-center justify-center gap-2"
          >
            {needsBootstrap ? <UserPlus className="h-4 w-4" /> : <LogIn className="h-4 w-4" />}
            {submitting
              ? "Authenticating..."
              : needsBootstrap
              ? "Initialize Platform Administrator"
              : "Sign In to DFIR-NEXUS"}
          </button>
        </form>
      </motion.div>

      {/* Public Certificate Verification Portal */}
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
        className="glass-panel rounded-3xl p-7 w-full max-w-md border border-[#59434D]/40"
      >
        <div className="flex items-center gap-2.5 mb-3">
          <Award className="h-5 w-5 text-[#DC143C]" />
          <h2 className="font-heading text-base font-bold">Case Certificate Verification</h2>
        </div>
        <p className="text-xs text-[#B59CA6] mb-4">
          Verify any DFIR-NEXUS case certificate by entering its Certificate ID or scanning its QR payload.
        </p>
        <form onSubmit={handleVerifyCert} className="flex gap-2">
          <input
            type="text"
            value={certQuery}
            onChange={(e) => setCertQuery(e.target.value)}
            placeholder="CERT-DFIR-XXXXXXXXXX"
            className="glass-input flex-1 rounded-xl px-3 py-2 text-xs"
          />
          <button type="submit" className="btn-ash px-4 py-2 rounded-xl text-xs font-semibold">
            Verify
          </button>
        </form>

        {certResult && (
          <div className="mt-4 rounded-xl bg-[#09090B]/70 border border-[#59434D]/50 p-3.5 text-xs space-y-1">
            {certResult.found ? (
              <>
                <div className="flex justify-between">
                  <span className="text-[#B59CA6]">Status:</span>
                  <span className={certResult.valid ? "text-green-400 font-bold" : "text-[#DC143C] font-bold"}>
                    {String(certResult.status)} ({certResult.valid ? "Signature Verified" : "Invalid / Revoked"})
                  </span>
                </div>
                <div><span className="text-[#B59CA6]">Case:</span> {String(certResult.case_code)} — {String(certResult.case_title)}</div>
                <div><span className="text-[#B59CA6]">Evidence Count:</span> {String(certResult.evidence_count)}</div>
                <div className="truncate"><span className="text-[#B59CA6]">SHA-256 Ref:</span> {String(certResult.primary_sha256)}</div>
                <p className="text-[10px] text-[#B59CA6] pt-1">{String(certResult.disclaimer)}</p>
              </>
            ) : (
              <div className="text-[#DC143C]">{String(certResult.message || "Certificate not found.")}</div>
            )}
          </div>
        )}
      </motion.div>
    </div>
  );
};
