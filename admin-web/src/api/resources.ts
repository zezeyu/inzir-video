// 各资源 API 模块（对应 ADMIN_DEV 第 4 章路径）。

import { http, request } from "./client";
import type {
  AdminAccount,
  Asset,
  AssetDetail,
  AuditEntry,
  BgmTrack,
  Category,
  EnumsPayload,
  Me,
  PageData,
  Tag,
  Template,
  TokenPair,
  UploadResult,
} from "./types";

// ---------------- 认证
export const authApi = {
  login: (username: string, password: string) =>
    http.post<TokenPair>("/auth/login", { username, password }),
  logout: () => http.post<void>("/auth/logout"),
  me: () => http.get<Me>("/auth/me"),
};

// ---------------- 枚举（前端唯一枚举来源）
export const enumsApi = {
  all: () => http.get<EnumsPayload>("/enums"),
};

// ---------------- 素材
export interface AssetQuery {
  keyword?: string;
  kind?: string;
  category_id?: string;
  tags?: string;
  source_type?: string;
  status?: string;
  page?: number;
  page_size?: number;
  sort?: string;
}

export const assetsApi = {
  list: (params: AssetQuery) => http.get<PageData<Asset>>("/assets", params),
  detail: (id: string) => http.get<AssetDetail>(`/assets/${id}`),
  update: (id: string, body: Partial<Pick<AssetDetail, "name" | "category_id" | "tags" | "license_note">>) =>
    http.put<AssetDetail>(`/assets/${id}`, body),
  setStatus: (id: string, action: "enable" | "disable") =>
    http.post<{ id: string; status: string }>(`/assets/${id}/status`, { action }),
  reselectCover: (id: string, body: { time?: number; crop?: "4:3" | "1:1" | "16:9" }) =>
    http.post<{ id: string; status: string }>(`/assets/${id}/cover`, body),
  batch: (ids: string[], action: string, payload: Record<string, unknown> = {}) =>
    http.post<{ changed: number }>("/assets/batch", { ids, action, payload }),
  remove: (id: string) => http.del<void>(`/assets/${id}`),
  status: (ids: string[]) =>
    http.get<{ items: { id: string; status: string; thumb_url: string }[] }>(
      "/assets/status",
      { ids: ids.join(",") }
    ),
  upload: (
    files: File[],
    onProgress?: (percent: number) => void
  ): Promise<{ items: UploadResult[] }> => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return request<{ items: UploadResult[] }>({
      method: "post",
      url: "/assets/uploads",
      data: form,
      timeout: 0, // 大文件上传不设超时
      onUploadProgress: (e) => {
        if (e.total) onProgress?.(Math.round((e.loaded / e.total) * 100));
      },
    });
  },
};

// ---------------- 分类 / 标签
export const taxonomyApi = {
  categories: () => http.get<{ items: Category[]; total: number }>("/categories"),
  createCategory: (body: {
    name: string;
    parent_id?: string | null;
    kind_scope?: "video" | "image" | "all" | null;
  }) => http.post<Category>("/categories", body),
  updateCategory: (id: string, body: { name?: string; sort_order?: number }) =>
    http.put<Category>(`/categories/${id}`, body),
  deleteCategory: (id: string) =>
    http.del<{ asset_count: number }>(`/categories/${id}`),
  tags: (q?: string) => http.get<{ items: Tag[]; total: number }>("/tags", { q }),
  createTag: (name: string) => http.post<Tag>("/tags", { name }),
  renameTag: (id: string, name: string) => http.put<Tag>(`/tags/${id}`, { name }),
  mergeTag: (id: string, targetId: string) =>
    http.post<{ moved_assets: number }>(`/tags/${id}/merge`, { target_id: targetId }),
  deleteTag: (id: string) => http.del<{ affected_assets: number }>(`/tags/${id}`),
};

// ---------------- 模板
export interface TemplateBody {
  name: string;
  description?: string;
  icon?: string;
  accent?: string;
  subtitle_template: string;
  voice_template: string;
  transition?: string;
  clip_duration: number;
  clip_speed: number;
  bgm_type: string;
  bgm_volume: number;
  title_style?: string;
  keywords?: string[];
}

export const templatesApi = {
  list: (params?: { status?: string; keyword?: string }) =>
    http.get<{ items: Template[]; total: number }>("/templates", params),
  detail: (id: string) => http.get<Template>(`/templates/${id}`),
  create: (body: TemplateBody) => http.post<Template>("/templates", body),
  update: (id: string, body: TemplateBody) => http.put<Template>(`/templates/${id}`, body),
  publish: (id: string) =>
    http.post<Template>(`/templates/${id}/publish`, { confirmed: true }),
  offline: (id: string) => http.post<Template>(`/templates/${id}/offline`),
  duplicate: (id: string) => http.post<Template>(`/templates/${id}/duplicate`),
  remove: (id: string) => http.del<void>(`/templates/${id}`),
  uploadCover: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return http.post<{ cover_key: string; cover_url: string }>(
      `/templates/${id}/cover`,
      form
    );
  },
};

// ---------------- 操作日志
export const auditApi = {
  list: (params?: { action?: string; page?: number; page_size?: number }) =>
    http.get<PageData<AuditEntry>>("/audit-logs", params),
};

// ---------------- 桌面端同步（P1 预留，本期只读）
export const syncApi = {
  templates: () => http.get<{ items: Template[]; total: number }>("/sync/templates"),
};

// ---------------- 账号管理（C-05，仅管理员）
export const accountsApi = {
  list: () => http.get<{ items: AdminAccount[] }>("/accounts"),
  create: (body: { username: string; password: string; role: "admin" | "operator" }) =>
    http.post<AdminAccount>("/accounts", body),
  resetPassword: (id: string, new_password: string) =>
    http.post<AdminAccount>(`/accounts/${id}/password`, { new_password }),
  setStatus: (id: string, action: "enable" | "disable") =>
    http.post<AdminAccount>(`/accounts/${id}/status`, { action }),
};

// ---------------- BGM 曲库（C-02）
export const bgmApi = {
  list: (params?: { category?: string; status?: string }) =>
    http.get<{ items: BgmTrack[]; categories: string[] }>("/bgm", params),
  upload: (file: File, body: { name: string; category: string; license_note: string }) => {
    const form = new FormData();
    form.append("file", file);
    form.append("name", body.name);
    form.append("category", body.category);
    form.append("license_note", body.license_note);
    return request<BgmTrack>({ method: "post", url: "/bgm/upload", data: form, timeout: 0 });
  },
  update: (
    id: string,
    body: { name?: string; category?: string; license_note?: string; sort_order?: number }
  ) => http.put<BgmTrack>(`/bgm/${id}`, body),
  setStatus: (id: string, action: "publish" | "offline") =>
    http.post<BgmTrack>(`/bgm/${id}/status`, { action }),
};
