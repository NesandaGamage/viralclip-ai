import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, getAuthToken, setAuthToken } from "../lib/api";
import type { AuthTokenResponse, SystemConfigStatus, UserProfile } from "../types/api";

interface AuthContextValue {
  user: UserProfile | null;
  config: SystemConfigStatus | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
  refreshConfig: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [config, setConfig] = useState<SystemConfigStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshConfig = useCallback(async () => {
    try {
      const cfg = await api.get<SystemConfigStatus>("/api/config/status");
      setConfig(cfg);
    } catch {
      // Backend might be temporarily unreachable
    }
  }, []);

  const refreshUser = useCallback(async () => {
    if (!getAuthToken()) {
      setUser(null);
      return;
    }
    try {
      const profile = await api.get<UserProfile>("/api/auth/me");
      setUser(profile);
    } catch {
      setAuthToken(null);
      setUser(null);
    }
  }, []);

  useEffect(() => {
    (async () => {
      await Promise.all([refreshConfig(), refreshUser()]);
      setLoading(false);
    })();
  }, [refreshConfig, refreshUser]);

  const login = async (email: string, password: string) => {
    const res = await api.post<AuthTokenResponse>("/api/auth/login", { email, password });
    setAuthToken(res.access_token);
    setUser(res.user);
  };

  const register = async (email: string, password: string, fullName: string) => {
    const res = await api.post<AuthTokenResponse>("/api/auth/register", {
      email,
      password,
      full_name: fullName,
    });
    setAuthToken(res.access_token);
    setUser(res.user);
  };

  const logout = () => {
    setAuthToken(null);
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
