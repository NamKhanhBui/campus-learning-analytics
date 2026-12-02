"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api-client";
import { initTelemetryAutoSync } from "@/lib/telemetry-sdk";

export interface StudentProfileInfo {
  student_code: string;
  cohort: string;
  major: string;
  class_name: string;
}

export interface InstructorProfileInfo {
  faculty: string;
  academic_title?: string | null;
}

export interface AuthUser {
  user_id: string;
  email: string;
  full_name: string;
  is_active?: boolean;
  roles: string[];
  created_at?: string | null;
  student_profile?: StudentProfileInfo | null;
  instructor_profile?: InstructorProfileInfo | null;
  assigned_courses?: string[];
}

export interface SelfRegisterInput {
  email: string;
  password: string;
  full_name: string;
  role: "student" | "instructor";
  grade_level?: "10" | "11" | "12";
  class_name?: string;
  major?: string;
  faculty?: string;
  academic_title?: string;
}

interface AuthContextValue {
  user: AuthUser | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string, rememberMe?: boolean) => Promise<AuthUser>;
  registerAccount: (payload: SelfRegisterInput) => Promise<AuthUser>;
  refreshMe: () => Promise<AuthUser | null>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return (
    window.localStorage.getItem("cla_access_token") ||
    window.sessionStorage.getItem("cla_access_token")
  );
}

function persistSessionToken(token: string, rememberMe: boolean, email: string) {
  if (typeof window === "undefined") return;
  if (rememberMe) {
    window.localStorage.setItem("cla_access_token", token);
    window.sessionStorage.removeItem("cla_access_token");
    window.localStorage.setItem("cla_remember_me", "1");
    window.localStorage.setItem("cla_remembered_email", email);
  } else {
    window.sessionStorage.setItem("cla_access_token", token);
    window.localStorage.removeItem("cla_access_token");
    window.localStorage.setItem("cla_remember_me", "0");
    window.localStorage.removeItem("cla_remembered_email");
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    initTelemetryAutoSync();
    const saved = readStoredToken();
    if (!saved) {
      setLoading(false);
      return;
    }
    setToken(saved);
    apiFetch<AuthUser>("/auth/me", { token: saved })
      .then((me) => setUser(me))
      .catch(() => {
        window.localStorage.removeItem("cla_access_token");
        window.sessionStorage.removeItem("cla_access_token");
        setToken(null);
      })
      .finally(() => setLoading(false));
  }, []);

  async function login(email: string, password: string, rememberMe = true): Promise<AuthUser> {
    const res = await apiFetch<{ access_token: string }>("/auth/login", {
      method: "POST",
      token: null,
      body: JSON.stringify({ email, password, remember_me: rememberMe }),
    });
    persistSessionToken(res.access_token, rememberMe, email);
    setToken(res.access_token);
    const me = await apiFetch<AuthUser>("/auth/me", { token: res.access_token });
    setUser(me);
    return me;
  }

  async function registerAccount(payload: SelfRegisterInput): Promise<AuthUser> {
    const res = await apiFetch<{ access_token: string }>("/auth/self-register", {
      method: "POST",
      token: null,
      body: JSON.stringify(payload),
    });
    persistSessionToken(res.access_token, true, payload.email);
    setToken(res.access_token);
    const me = await apiFetch<AuthUser>("/auth/me", { token: res.access_token });
    setUser(me);
    return me;
  }

  const refreshMe = useCallback(async (): Promise<AuthUser | null> => {
    const activeToken = token || readStoredToken();
    if (!activeToken) return null;
    const me = await apiFetch<AuthUser>("/auth/me", { token: activeToken });
    setUser((prev) => (prev && JSON.stringify(prev) === JSON.stringify(me) ? prev : me));
    return me;
  }, [token]);

  function logout() {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("cla_access_token");
      window.sessionStorage.removeItem("cla_access_token");
    }
    setToken(null);
    setUser(null);
  }

  return (
    <AuthContext.Provider value={{ user, token, loading, login, registerAccount, refreshMe, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}