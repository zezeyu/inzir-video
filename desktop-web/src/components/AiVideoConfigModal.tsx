import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Loader2, X } from "lucide-react";
import { useState } from "react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { ApiError, get, put } from "../lib/api";
import { useI18n } from "../lib/i18n";

interface Provider {
  id: string;
  name: string;
  configured: boolean;
}

export function AiVideoConfigModal({
  selected,
  onSelect,
  onClose,
}: {
  selected: string | null;
  onSelect: (id: string) => void;
  onClose: () => void;
}) {
  const { lang } = useI18n();
  const qc = useQueryClient();
  const [editing, setEditing] = useState<string | null>(null);
  const [key, setKey] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const q = useQuery({
    queryKey: ["video-providers"],
    queryFn: () => get<Provider[]>("/api/settings/video-providers"),
  });

  const save = async (id: string) => {
    setSaving(true);
    setError("");
    try {
      await put(`/api/settings/video-providers/${encodeURIComponent(id)}`, { api_key: key });
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["video-providers"] }),
        qc.invalidateQueries({ queryKey: ["video-sources"] }),
        qc.invalidateQueries({ queryKey: ["quote"] }),
      ]);
      onSelect(id);
      setEditing(null);
      setKey("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : (lang === "zh" ? "保存失败，请重试" : "Could not save. Try again."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="presentation">
      <div className="absolute inset-0 bg-black/50" onClick={onClose} />
      <div className="relative w-full max-w-xl max-h-[90vh] overflow-y-auto rounded-2xl bg-white p-6 shadow-lift" role="dialog" aria-modal="true" aria-label={lang === "zh" ? "配置 AI 生成画面" : "Set up AI video"}>
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-xl font-extrabold">{lang === "zh" ? "配置 AI 生成画面" : "Set up AI video"}</h2>
            <p className="mt-1 text-sm text-ink-mute">{lang === "zh" ? "选一家画面服务，这条视频会使用它生成镜头。" : "Choose the service that will create shots for this video."}</p>
          </div>
          <button type="button" onClick={onClose} aria-label={lang === "zh" ? "关闭" : "Close"} className="rounded-lg p-2 hover:bg-canvas"><X size={18} /></button>
        </div>
        {q.isLoading && <div className="py-8 text-sm text-ink-mute"><Loader2 className="inline animate-spin" size={16} /> {lang === "zh" ? "正在加载…" : "Loading…"}</div>}
        {q.isError && <div className="mt-5 flex items-center gap-3 text-sm text-red-600">{lang === "zh" ? "服务列表加载失败" : "Could not load services"}<Button size="sm" variant="outline" onClick={() => q.refetch()}>{lang === "zh" ? "重试" : "Retry"}</Button></div>}
        <div className="mt-5 space-y-3">
          {q.data?.map((provider) => (
            <div key={provider.id} className={`rounded-2xl border p-4 ${selected === provider.id ? "border-primary bg-primary-tint/40" : "border-line"}`}>
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="font-bold">{provider.name}</div>
                  <div className="text-xs text-ink-mute mt-1">{provider.configured ? (lang === "zh" ? "已配置" : "Ready") : (lang === "zh" ? "尚未配置" : "Setup needed")}</div>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" onClick={() => { setEditing(provider.id); setKey(""); setError(""); }}>{lang === "zh" ? (provider.configured ? "更换口令" : "填写口令") : (provider.configured ? "Change key" : "Add key")}</Button>
                  {provider.configured && <Button size="sm" onClick={() => onSelect(provider.id)}>{selected === provider.id && <Check size={14} />}{lang === "zh" ? (selected === provider.id ? "已选" : "选用") : (selected === provider.id ? "Selected" : "Select")}</Button>}
                </div>
              </div>
              {editing === provider.id && (
                <div className="mt-4 flex gap-2">
                  <Input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder={lang === "zh" ? "粘贴服务口令" : "Paste service key"} aria-label={lang === "zh" ? "服务口令" : "Service key"} />
                  <Button onClick={() => save(provider.id)} disabled={saving || !key.trim()}>{saving ? <Loader2 className="animate-spin" size={15} /> : null}{lang === "zh" ? "保存并选用" : "Save and select"}</Button>
                </div>
              )}
            </div>
          ))}
        </div>
        {error && <p className="mt-3 text-sm text-red-600" role="alert">{error}</p>}
        <p className="mt-5 text-xs text-ink-mute">{lang === "zh" ? "生成前会先展示用量，确认后才开始。" : "Usage is shown before you confirm generation."}</p>
      </div>
    </div>
  );
}
