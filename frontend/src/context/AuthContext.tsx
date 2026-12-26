import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  api,
  getAuthToken,
  getRefreshToken,
  hasBackendUrlConfigured,
  hydrateSessionTokens,
  saveSessionTokens,
  setOnUnauthorized,
} from "../lib/api";
import { hideNativeSplash, hydrateApiBaseUrl } from "../lib/native";
import type { AuthTokenResponse, SystemConfigStatus, UserProfile } from "../types/api";

interface AuthContextValue {
  user: UserProfile | null;
  config: SystemConfigStatus | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  refreshConfig: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [config, setConfig] = useState<SystemConfigStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshConfig = useCallback(async () => {
    if (!hasBackendUrlConfigured()) {
      setConfig(null);
      return;
    }
    try {
      const cfg = await api.get<SystemConfigStatus>("/api/config/status");
      setConfig(cfg);
    } catch {
      // Backend might be offline or URL misconfigured
    }
  }, []);

  const refreshUser = useCallback(async () => {
    if (!hasBackendUrlConfigured() || (!getAuthToken() && !getRefreshToken())) {
      setUser(null);
      return;
    }
    try {
      const profile = await api.get<UserProfile>("/api/auth/me");
      setUser(profile);
    } catch {
      await saveSessionTokens(null, null);
      setUser(null);
    }
  }, []);

  useEffect(() => {
    setOnUnauthorized(() => {
      setUser(null);
    });
    (async () => {
      await Promise.all([hydrateApiBaseUrl(), hydrateSessionTokens()]);
      await Promise.all([refreshConfig(), refreshUser()]);
      setLoading(false);
      await hideNativeSplash();
    })();
    return () => setOnUnauthorized(null);
  }, [refreshConfig, refreshUser]);

  const login = async (email: string, password: string) => {
    const res = await api.post<AuthTokenResponse>("/api/auth/login", { email, password });
    await saveSessionTokens(res.access_token, res.refresh_token ?? null);
    setUser(res.user);
    await refreshConfig();
  };

  const register = async (email: string, password: string, fullName: string) => {
    const res = await api.post<AuthTokenResponse>("/api/auth/register", {
      email,
      password,
      full_name: fullName,
    });
    await saveSessionTokens(res.access_token, res.refresh_token ?? null);
    setUser(res.user);
    await refreshConfig();
  };

  const logout = async () => {
    const rt = getRefreshToken();
    try {
      if (rt && hasBackendUrlConfigured()) {
        await api.post("/api/auth/logout", { refresh_token: rt });
      }
    } catch {
      // Always clear local session even when offline
    }
    await saveSessionTokens(null, null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, config, loading, login, register, logout, refreshUser, refreshConfig }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
