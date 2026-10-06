// 登录态上下文：当前用户 + 角色（菜单/按钮可见性，C-02 前端侧）。

import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { authApi } from "./api/resources";
import type { Me } from "./api/types";
import { tokenStore, BizHttpError } from "./api/client";

interface AuthState {
  me: Me | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState>({
  me: null,
  isLoading: true,
  isAuthenticated: false,
  logout: async () => {},
});

export function useAuth() {
  return useContext(AuthContext);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [hasToken, setHasToken] = useState(() => !!tokenStore.access);

  const { data: me, isLoading, error } = useQuery({
    queryKey: ["me"],
    queryFn: authApi.me,
    enabled: hasToken,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });

  useEffect(() => {
    if (!hasToken) return;
    // 只有明确的登录失效才清凭证；网络抖动/服务重启不能把人踢下线
    if (!isLoading && !me && error instanceof BizHttpError && error.code === 40101) {
      setHasToken(false);
      tokenStore.clear();
    }
  }, [isLoading, me, error, hasToken]);

  const logout = async () => {
    try {
      await authApi.logout();
    } catch {
      // 注销接口失败不阻塞本地退出
    }
    tokenStore.clear();
    setHasToken(false);
    location.href = "/login";
  };

  return (
    <AuthContext.Provider
      value={{
        me: me ?? null,
        isLoading: hasToken && isLoading,
        isAuthenticated: !!me,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}
