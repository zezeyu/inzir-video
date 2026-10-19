import { create } from "zustand";

export interface WizardState {
  step: number;
  /** 画面三档：local / stock / ai */
  source: "local" | "stock" | "ai";
  aiVideoProvider: string | null;
  materialIds: string[];
  subject: string;
  script: string;
  tonePreset: string;
  packagingTemplate: string;
  stylePackId: string | null;
  voiceName: string;
  /** 背景音乐：random=智能配乐 / custom=我的配乐 / none=无配乐 */
  bgmMode: "random" | "custom" | "none";
  bgmFile: string;
  bgmVolume: number;
  videoCount: number;
  merchantProfileId: string | null;
  directorPlan: Record<string, unknown> | null;
  taskId: string | null;
  set: (patch: Partial<WizardState>) => void;
  toggleMaterial: (id: string) => void;
  reset: () => void;
}

const initial = {
  step: 1,
  source: "local" as const,
  aiVideoProvider: null,
  materialIds: [],
  subject: "",
  script: "",
  tonePreset: "",
  packagingTemplate: "auto",
  stylePackId: null,
  voiceName: "",
  bgmMode: "random" as const,
  bgmFile: "",
  bgmVolume: 15,
  videoCount: 1,
  merchantProfileId: null,
  directorPlan: null,
  taskId: null,
};

export const useWizard = create<WizardState>((set) => ({
  ...initial,
  set: (patch) => set(patch),
  toggleMaterial: (id) =>
    set((s) => ({
      materialIds: s.materialIds.includes(id)
        ? s.materialIds.filter((m) => m !== id)
        : [...s.materialIds, id],
    })),
  reset: () => set(initial),
}));
