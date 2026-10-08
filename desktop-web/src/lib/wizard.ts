import { create } from "zustand";

export interface WizardState {
  step: number;
  /** 画面三档：local / stock / ai */
  source: "local" | "stock" | "ai";
  materialIds: string[];
  subject: string;
  script: string;
  tonePreset: string;
  packagingTemplate: string;
  stylePackId: string | null;
  voiceName: string;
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
  materialIds: [],
  subject: "",
  script: "",
  tonePreset: "",
  packagingTemplate: "auto",
  stylePackId: null,
  voiceName: "",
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
