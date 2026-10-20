/**
 * 本地接口层客户端：http://127.0.0.1:8765
 * 信封 {code, message, data}，code !== 0 即抛错（message 已是人话）。
 */

export const API_BASE = import.meta.env.DEV && import.meta.env.VITE_API_BASE
  ? import.meta.env.VITE_API_BASE
  : "http://127.0.0.1:8765";

export interface Envelope<T> {
  code: number;
  message: string;
  data: T;
}

export class ApiError extends Error {
  code: number;
  constructor(code: number, message: string) {
    super(message);
    this.code = code;
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  const env = (await resp.json()) as Envelope<T>;
  if (env.code !== 0) {
    throw new ApiError(env.code, env.message || "出了点小问题，请稍后重试");
  }
  return env.data;
}

export const get = <T>(path: string) => api<T>(path);
export const post = <T>(path: string, body: unknown) =>
  api<T>(path, { method: "POST", body: JSON.stringify(body) });
export const patch = <T>(path: string, body: unknown) =>
  api<T>(path, { method: "PATCH", body: JSON.stringify(body) });
export const put = <T>(path: string, body: unknown) =>
  api<T>(path, { method: "PUT", body: JSON.stringify(body) });
export const del = <T>(path: string) => api<T>(path, { method: "DELETE" });

/** 文件上传（multipart，不走 JSON 信封头）。 */
export async function postForm<T>(path: string, form: FormData): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    body: form,
  });
  const env = (await resp.json()) as Envelope<T>;
  if (env.code !== 0) {
    throw new ApiError(env.code, env.message || "上传失败，请稍后重试");
  }
  return env.data;
}

export interface TaskStage {
  key: string;
  name: string;
  state: "done" | "doing" | "todo";
}

export interface TaskView {
  task_id: string;
  status: "working" | "done" | "failed";
  progress: number;
  stage: string | null;
  stages: TaskStage[];
  subject: string;
  title: string;
  script: string;
  error: string | null;
  failed_stage?: string | null;
  video_files: string[];
  combined_video?: string | null;
  video_url?: string | null;
  video_urls: string[];
  updated_at?: string | null;
}

export interface PageData<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

/** 任务进度订阅：SSE 优先，失败时 1 秒轮询兜底。返回取消函数。 */
export function subscribeTaskEvents(
  taskId: string,
  onEvent: (view: TaskView) => void,
  onGone?: () => void,
): () => void {
  let stopped = false;
  let es: EventSource | null = null;
  let timer: ReturnType<typeof setInterval> | null = null;

  const stop = () => {
    stopped = true;
    es?.close();
    if (timer) clearInterval(timer);
  };

  const pollFallback = () => {
    const tick = async () => {
      if (stopped) return;
      try {
        const view = await get<TaskView>(`/api/tasks/${taskId}`);
        onEvent(view);
        if (view.status !== "working" && timer) {
          clearInterval(timer);
          timer = null;
          stopped = true;
        }
      } catch (error) {
        if (error instanceof ApiError && error.code === 40401) {
          onGone?.();
          stop();
        }
        // 临时网络故障留给下一轮重试。
      }
    };
    void tick();
    timer = setInterval(tick, 1000);
  };

  try {
    es = new EventSource(`${API_BASE}/api/tasks/${taskId}/events`);
    es.onmessage = (e) => {
      try {
        const view = JSON.parse(e.data) as TaskView;
        onEvent(view);
        if (view.status !== "working") stop();
      } catch {
        /* 忽略坏帧 */
      }
    };
    es.addEventListener("gone", () => {
      onGone?.();
      stop();
    });
    es.onerror = () => {
      es?.close();
      es = null;
      if (!stopped) pollFallback();
    };
  } catch {
    pollFallback();
  }

  return stop;
}

/** 本地媒体地址拼装（/media 挂在根下）。 */
export const mediaUrl = (path: string) =>
  path.startsWith("/") ? `${API_BASE}${path}` : path;

/** 文件下载（导出类接口直接返回文件流，不走 JSON 信封）。 */
export async function downloadFile(path: string, fallbackName: string) {
  const resp = await fetch(`${API_BASE}${path}`);
  if (!resp.ok) throw new ApiError(resp.status, "下载失败，请稍后重试");
  const blob = await resp.blob();
  const cd = resp.headers.get("Content-Disposition") || "";
  const m = cd.match(/filename=([^;]+)/);
  const name = (m?.[1] ?? fallbackName).replace(/["']/g, "");
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
