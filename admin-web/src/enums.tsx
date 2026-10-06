// 枚举上下文：登录后拉一次 /api/v1/enums，注册网页字体。
// 所有下拉/渲染只从这里取数 —— 前端不硬编码任何枚举 id（硬约束）。

import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { enumsApi } from "./api/resources";
import type { EnumsPayload } from "./api/types";

interface EnumsState {
  enums: EnumsPayload | null;
  loading: boolean;
  ready: boolean;
}

const EnumsContext = createContext<EnumsState>({ enums: null, loading: true, ready: false });

export function useEnums() {
  return useContext(EnumsContext);
}

/** 把服务端下发的字体注册为 @font-face（FontFace API，兼容 Chrome90+/Safari15+）。 */
async function registerFonts(fonts: { family: string; url: string }[]) {
  for (const font of fonts) {
    try {
      const face = new FontFace(font.family, `url(${font.url})`, {
        display: "block",
      });
      await face.load();
      document.fonts.add(face);
    } catch {
      // 字体加载失败降级系统字族，不阻塞渲染
      console.warn("字体加载失败，使用系统字体兜底:", font.family);
    }
  }
}

export function EnumsProvider({ children }: { children: ReactNode }) {
  const [enums, setEnums] = useState<EnumsPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    enumsApi
      .all()
      .then(async (data) => {
        if (cancelled) return;
        setEnums(data);
        await registerFonts(data.fonts);
        if (!cancelled) setReady(true);
      })
      .catch((err) => {
        console.error("枚举加载失败", err);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <EnumsContext.Provider value={{ enums, loading, ready }}>
      {children}
    </EnumsContext.Provider>
  );
}

// ---------------- 便捷取值（防散落查找逻辑）

export function useSubtitleTemplate(id: string) {
  const { enums } = useEnums();
  return enums?.subtitle_templates.find((t) => t.id === id) ?? null;
}

export function useTitleStyle(id: string) {
  const { enums } = useEnums();
  if (!id) return null;
  return enums?.title_styles.find((t) => t.id === id) ?? null;
}

export function useVoiceTemplate(id: string) {
  const { enums } = useEnums();
  return enums?.voice_templates.find((t) => t.id === id) ?? null;
}

export function useTransition(id: string) {
  const { enums } = useEnums();
  return enums?.transitions.find((t) => t.id === id) ?? null;
}

export function useBgmType(id: string) {
  const { enums } = useEnums();
  return enums?.bgm_types.find((t) => t.id === id) ?? null;
}
