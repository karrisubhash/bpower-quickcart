import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, getToken, setToken } from "./api";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(!getToken()); // nothing to verify when there is no stored token

  useEffect(() => {
    if (!getToken()) return;
    api("/api/auth/me")
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setReady(true));
  }, []);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  // the API wrapper fires this when a token is rejected (expired / account disabled)
  useEffect(() => {
    window.addEventListener("qc:unauthorized", logout);
    return () => window.removeEventListener("qc:unauthorized", logout);
  }, [logout]);

  const accept = useCallback((res) => {
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const value = useMemo(
    () => ({
      user,
      ready,
      logout,
      refreshUser: () => api("/api/auth/me").then(setUser),
      login: async (email, password) => accept(await api("/api/auth/login", { method: "POST", body: { email, password } })),
      register: async (body) => accept(await api("/api/auth/register", { method: "POST", body })),
      registerVendor: async (body) => accept(await api("/api/auth/register-vendor", { method: "POST", body })),
    }),
    [user, ready, logout, accept],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const homeFor = (user) => (user?.role === "admin" ? "/admin" : user?.role === "vendor" ? "/vendor" : "/shop");
