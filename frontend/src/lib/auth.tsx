"use client";

/**
 * Състояние на входа: текущият потребител, неговите бизнеси и избраният бизнес.
 * Избраният бизнес се помни в localStorage (само id, без лични данни).
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { ApiError, authApi, businessApi } from "@/lib/api";
import type { Business, RegisterInput, User } from "@/lib/types";

const BUSINESS_STORAGE_KEY = "growthbuddy.businessId";

type Status = "loading" | "authenticated" | "anonymous";

interface AuthContextValue {
  status: Status;
  user: User | null;
  businesses: Business[];
  currentBusiness: Business | null;
  selectBusiness: (id: number) => void;
  login: (email: string, password: string) => Promise<void>;
  register: (input: RegisterInput) => Promise<void>;
  logout: () => Promise<void>;
  /** Добавя нов бизнес в списъка и го прави избран. */
  addBusiness: (business: Business) => void;
  /** Заменя бизнеса в списъка след редакция (my_role остава от сървъра). */
  updateBusiness: (business: Business) => void;
  /** Махна бизнеса от списъка (напр. след напускане) и избира друг. */
  removeBusiness: (id: number) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readStoredBusinessId(): number | null {
  const raw = window.localStorage.getItem(BUSINESS_STORAGE_KEY);
  const id = raw ? Number.parseInt(raw, 10) : NaN;
  return Number.isFinite(id) ? id : null;
}

function storeBusinessId(id: number | null): void {
  if (id === null) window.localStorage.removeItem(BUSINESS_STORAGE_KEY);
  else window.localStorage.setItem(BUSINESS_STORAGE_KEY, String(id));
}

function isAnonymousError(error: unknown): boolean {
  // Без сесия DRF (SessionAuthentication) връща 403, не 401.
  return error instanceof ApiError && (error.status === 401 || error.status === 403);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUser] = useState<User | null>(null);
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [businessId, setBusinessId] = useState<number | null>(null);

  const applySession = useCallback(async (sessionUser: User) => {
    const list = await businessApi.list();
    const stored = readStoredBusinessId();
    const selected = list.find((b) => b.id === stored) ?? list[0] ?? null;
    storeBusinessId(selected?.id ?? null);
    setUser(sessionUser);
    setBusinesses(list);
    setBusinessId(selected?.id ?? null);
    setStatus("authenticated");
  }, []);

  const clearSession = useCallback(() => {
    storeBusinessId(null);
    setUser(null);
    setBusinesses([]);
    setBusinessId(null);
    setStatus("anonymous");
  }, []);

  useEffect(() => {
    let cancelled = false;
    authApi
      .me()
      .then((me) => (cancelled ? undefined : applySession(me)))
      // Без сесия (или без връзка) показваме екрана за вход; мрежовата
      // грешка ще се види там при опит за вход.
      .catch(() => {
        if (!cancelled) clearSession();
      });
    return () => {
      cancelled = true;
    };
  }, [applySession, clearSession]);

  const login = useCallback(
    async (email: string, password: string) => {
      const me = await authApi.login(email, password);
      await applySession(me);
    },
    [applySession],
  );

  const register = useCallback(
    async (input: RegisterInput) => {
      const me = await authApi.register(input);
      await applySession(me);
    },
    [applySession],
  );

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch (error) {
      // Изтекла сесия: потребителят и без това е излязъл.
      if (!isAnonymousError(error)) throw error;
    }
    clearSession();
  }, [clearSession]);

  const selectBusiness = useCallback((id: number) => {
    storeBusinessId(id);
    setBusinessId(id);
  }, []);

  const addBusiness = useCallback((business: Business) => {
    setBusinesses((list) =>
      [...list.filter((b) => b.id !== business.id), business].sort(
        (a, b) => a.name.localeCompare(b.name, "bg") || a.id - b.id,
      ),
    );
    storeBusinessId(business.id);
    setBusinessId(business.id);
  }, []);

  const updateBusiness = useCallback((business: Business) => {
    setBusinesses((list) =>
      list.map((b) => (b.id === business.id ? { ...b, ...business, my_role: business.my_role ?? b.my_role } : b)),
    );
  }, []);

  const removeBusiness = useCallback(
    (id: number) => {
      const rest = businesses.filter((b) => b.id !== id);
      const next = businessId === id ? (rest[0]?.id ?? null) : businessId;
      setBusinesses(rest);
      storeBusinessId(next);
      setBusinessId(next);
    },
    [businesses, businessId],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      businesses,
      currentBusiness: businesses.find((b) => b.id === businessId) ?? null,
      selectBusiness,
      login,
      register,
      logout,
      addBusiness,
      updateBusiness,
      removeBusiness,
    }),
    [
      status,
      user,
      businesses,
      businessId,
      selectBusiness,
      login,
      register,
      logout,
      addBusiness,
      updateBusiness,
      removeBusiness,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>.");
  return context;
}
