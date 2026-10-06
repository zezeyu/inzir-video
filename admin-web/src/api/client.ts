// Axios 实例：统一响应包封、Token 注入、401 自动换发。
// 界面文案不含开发者词汇；错误信息以后端 message（已面向运营）为准。

import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";
import type { Envelope } from "./types";

const ACCESS_KEY = "inzir_admin_access";
const REFRESH_KEY = "inzir_admin_refresh";

export const tokenStore = {
  get access() {
    return localStorage.getItem(ACCESS_KEY) || "";
  },
  get refresh() {
    return localStorage.getItem(REFRESH_KEY) || "";
  },
  save(access: string, refresh: string) {
    localStorage.setItem(ACCESS_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

export const client = axios.create({ baseURL: "/api/v1", timeout: 30000 });

client.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const access = tokenStore.access;
  if (access && config.headers) {
    config.headers.Authorization = `Bearer ${access}`;
  }
  return config;
});

let refreshing: Promise<string | null> | null = null;

async function refreshAccess(): Promise<string | null> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const resp = await axios.post<Envelope<{ access_token: string; refresh_token: string }>>(
          "/api/v1/auth/refresh",
          { refresh_token: tokenStore.refresh }
        );
        const data = resp.data.data;
        tokenStore.save(data.access_token, data.refresh_token);
        return data.access_token;
      } catch {
        tokenStore.clear();
        return null;
      } finally {
        refreshing = null;
      }
    })();
  }
  return refreshing;
}

client.interceptors.response.use(
  (resp) => resp,
  async (error: AxiosError<Envelope<null>>) => {
    const original = error.config as InternalAxiosRequestConfig & { _retried?: boolean };
    if (error.response?.status === 401 && original && !original._retried) {
      original._retried = true;
      const access = await refreshAccess();
      if (access) {
        original.headers = original.headers || {};
        original.headers.Authorization = `Bearer ${access}`;
        return client(original);
      }
      // 换发失败 → 回登录页（跳转由调用方/守卫处理）
      if (!location.pathname.startsWith("/login")) {
        location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

/** 业务错误（code≠0）统一抛出，message 可直接展示给运营人员。 */
export class BizHttpError extends Error {
  code: number;
  constructor(code: number, message: string) {
    super(message);
    this.code = code;
  }
}

export async function request<T>(config: Parameters<typeof client.request>[0]): Promise<T> {
  try {
    const resp = await client.request<Envelope<T>>(config);
    const body = resp.data;
    if (body.code !== 0) {
      throw new BizHttpError(body.code, body.message);
    }
    return body.data;
  } catch (err) {
    if (err instanceof BizHttpError) throw err;
    if (axios.isAxiosError(err)) {
      const body = err.response?.data as Envelope<null> | undefined;
      if (body && typeof body.code === "number" && body.code !== 0) {
        throw new BizHttpError(body.code, body.message);
      }
      throw new BizHttpError(50001, "网络不太顺畅，请稍后重试");
    }
    throw err;
  }
}

export const http = {
  get: <T>(url: string, params?: object) =>
    request<T>({ method: "get", url, params }),
  post: <T>(url: string, data?: unknown) => request<T>({ method: "post", url, data }),
  put: <T>(url: string, data?: unknown) => request<T>({ method: "put", url, data }),
  del: <T>(url: string) => request<T>({ method: "delete", url }),
};
