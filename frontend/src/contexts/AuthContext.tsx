import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, getAuthToken, setAuthToken } from "../services/api";
import { UserProfile } from "../types";

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  needsBootstrap: boolean;
  login: (username: string, password: string) => Promise<void>;
  bootstrapAdmin: (payload: { username: string; email: string; full_name: string; password: string }) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [needsBootstrap, setNeedsBootstrap] = useState(false);

  const checkBootstrapAndSession = useCallback(async () => {
    setLoading(true);
    try {
      const status = await apiRequest<{ needs_bootstrap: boolean }>("/auth/status");
      setNeedsBootstrap(status.needs_bootstrap);
      const token = getAuthToken();
      if (token && !status.needs_bootstrap) {
        const me = await apiRequest<UserProfile>("/auth/me");
        setUser(me);
      } else {
        setUser(null);
      }
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    checkBootstrapAndSession();
    const onExpired = () => setUser(null);
    window.addEventListener("dfir-auth-expired", onExpired);
    return () => window.removeEventListener("dfir-auth-expired", onExpired);
  }, [checkBootstrapAndSession]);

  const login = async (username: string, password: string) => {
    const res = await apiRequest<{ access_token: string; user: UserProfile }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    setAuthToken(res.access_token);
    setUser(res.user);
    setNeedsBootstrap(false);
  };

  const bootstrapAdmin = async (payload: { username: string; email: string; full_name: string; password: string }) => {
    const res = await apiRequest<{ access_token: string; user: UserProfile }>("/auth/bootstrap-admin", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setAuthToken(res.access_token);
    setUser(res.user);
    setNeedsBootstrap(false);
  };

  const logout = async () => {
    try {
      if (getAuthToken()) {
        await apiRequest("/auth/logout", { method: "POST" });
      }
    } catch {
      // ignore logout transport error
    }
    setAuthToken(null);
    setUser(null);
  };

  const refreshUser = async () => {
    const me = await apiRequest<UserProfile>("/auth/me");
    setUser(me);
  };

  return (
    <AuthContext.Provider value={{ user, loading, needsBootstrap, login, bootstrapAdmin, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
