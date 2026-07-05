import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { apiFetch, getToken, setToken } from "../lib/api";

export type Role = "swimmer" | "admin";

export interface User {
  id?: number;
  name: string;
  email: string;
  role: Role;
  age?: number | null;
  strokeSpecialty?: string | null;
  club?: string | null;
  location?: string | null;
  profileImage?: string | null;
  signupDate?: string | null;
  analysisStatus?: "pending" | "analyzed";
  hasVideo?: boolean;
}

export interface SignupData {
  name: string;
  email: string;
  password: string;
  role: Role;
  adminCode: string;
}

interface AuthResponse {
  token: string;
  user: User;
}

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  signup: (data: SignupData) => Promise<User>;
  logout: () => void;
  /** Adopt a token+user returned by e.g. the reset-password flow. */
  adoptSession: (res: AuthResponse) => void;
  /** Replace the current user object (e.g. after a profile edit). */
  setUser: (user: User) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  // On boot, hydrate the session from a stored token (if any).
  useEffect(() => {
    let active = true;
    async function hydrate() {
      if (!getToken()) {
        setLoading(false);
        return;
      }
      try {
        const me = await apiFetch<User>("/auth/me");
        if (active) setUser(me);
      } catch {
        setToken(null);
        if (active) setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    }
    hydrate();
    return () => {
      active = false;
    };
  }, []);

  function adoptSession(res: AuthResponse) {
    setToken(res.token);
    setUser(res.user);
  }

  async function login(email: string, password: string): Promise<User> {
    const res = await apiFetch<AuthResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    adoptSession(res);
    return res.user;
  }

  async function signup(data: SignupData): Promise<User> {
    // Role + adminCode are sent but the SERVER decides the actual role (a wrong
    // code silently yields a swimmer), so the returned user.role is authoritative.
    // Swimmers upload their video later, after signing in.
    const res = await apiFetch<AuthResponse>("/auth/signup", {
      method: "POST",
      body: JSON.stringify(data),
    });
    adoptSession(res);
    return res.user;
  }

  function logout() {
    setToken(null);
    setUser(null);
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, signup, logout, adoptSession, setUser }}>
      {children}
    </AuthContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within <AuthProvider>");
  return ctx;
}
