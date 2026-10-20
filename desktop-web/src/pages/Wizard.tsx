import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  ImagePlus,
  Loader2,
  Mic,
  Music,
  Play,
  Plus,
  Sparkles,
  Square,
  Upload,
  Volume2,
  Wand2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CoverCard } from "../components/CoverCard";
import { AiVideoConfigModal } from "../components/AiVideoConfigModal";
import { MaterialModal } from "../components/MaterialModal";
import { Stepper } from "../components/Stepper";
import VoicePickerModal from "../components/VoicePickerModal";
import { Button } from "../components/ui/button";
import { Card, CardBody } from "../components/ui/card";
import { Textarea } from "../components/ui/input";
import { API_BASE, ApiError, get, mediaUrl, post, postForm } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { useWizard } from "../lib/wizard";
import { voiceAvatar, voiceNickname } from "../lib/voiceMeta";
import { cn } from "../lib/utils";
import { CloneStudio } from "./Voice";

interface VideoSource {
  id: string;
  name: string;
  desc: string;
  engine_source: string;
  ready: boolean;
}

interface VideoProvider {
  id: string;
  name: string;
  configured: boolean;
}

interface AiQuote {
  provider: string;
  shots: number;
  estimated_seconds: number;
  max_seconds: number;
  charge_available: boolean;
  quote_id: string;
  currency?: string;
  estimated_credits?: number;
  max_credits?: number;
  resolution?: string;
  note: string;
}

interface Material {
  id: string;
  name: string;
  kind: string;
  media_url: string;
}

interface OptionItem {
  id: string;
  name: string;
  desc?: string;
  cover_url?: string | null;
}

interface Voice {
  id: string;
  name: string;
  note: string;
}

/* ---------------- 第①步：用什么画面 ---------------- */
function Step1() {
  const wiz = useWizard();
  const { t } = useI18n();
  const [aiConfigOpen, setAiConfigOpen] = useState(false);
  const [checkingAiProvider, setCheckingAiProvider] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [uploadSuccess, setUploadSuccess] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const qc = useQueryClient();
  const sourcesQ = useQuery({
    queryKey: ["video-sources"],
    queryFn: () => get<VideoSource[]>("/api/options/video-sources"),
  });
  const materialsQ = useQuery({
    queryKey: ["materials", ""],
    queryFn: () => get<Material[]>("/api/materials"),
    enabled: wiz.source === "local",
  });

  const sources = sourcesQ.data ?? [];
  const allMaterials = (materialsQ.data ?? []).filter(
    (material) => material.kind === "video" || material.kind === "image",
  );
  // 已选卡片从视频和图片的全量列表里找，并按用户选择顺序展示。
  const selectedOnes = wiz.materialIds
    .map((id) => allMaterials.find((m) => m.id === id))
    .filter((m): m is Material => Boolean(m));

  const selectAiSource = async () => {
    wiz.set({ source: "ai", videoCount: 1 });
    setCheckingAiProvider(true);
    try {
      const providers = await qc.fetchQuery({
        queryKey: ["video-providers"],
        queryFn: () => get<VideoProvider[]>("/api/settings/video-providers"),
      });
      const configured = providers.filter((provider) => provider.configured);
      if (configured.length === 0) {
        wiz.set({ aiVideoProvider: null });
        setAiConfigOpen(true);
        return;
      }
      const selected = configured.find((provider) => provider.id === wiz.aiVideoProvider)
        ?? configured[0];
      wiz.set({ aiVideoProvider: selected.id });
    } catch {
      setAiConfigOpen(true);
    } finally {
      setCheckingAiProvider(false);
    }
  };

  const upload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploading(true);
    setUploadError("");
    setUploadSuccess("");
    try {
      const newIds: string[] = [];
      for (const f of Array.from(files)) {
        const form = new FormData();
        form.append("file", f);
        const data = await postForm<{ id: string }>("/api/materials/upload", form);
        if (data?.id) newIds.push(data.id);
      }
      await qc.invalidateQueries({ queryKey: ["materials"] });
      // 自动选中刚上传的，新素材直接进片，不用再手动点
      if (newIds.length > 0) {
        wiz.set({ materialIds: [...wiz.materialIds, ...newIds] });
      }
      setUploadSuccess(`已上传 ${files.length} 个文件，已自动选中`);
    } catch (e) {
      setUploadError(e instanceof ApiError ? e.message : "上传失败，请稍后重试");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  return (
    <Card>
      <CardBody>
        <div className="text-[19px] font-extrabold">这条视频的画面用什么？</div>
        <div className="hint mb-5">
          {t("wizard.aiSourceHint")}
        </div>

        {sourcesQ.isLoading ? (
          <div className="flex items-center gap-2 text-ink-mute text-sm py-6">
            <Loader2 className="animate-spin" size={16} />
            正在加载…
          </div>
        ) : (
          <div className="grid grid-cols-3 gap-3">
            {sources.map((s) => {
              const sel = wiz.source === s.id;
              return (
                <button
                  key={s.id}
                  onClick={() => {
                    if (s.id === "ai") {
                      void selectAiSource();
                    } else {
                      wiz.set({ source: s.id as never });
                    }
                  }}
                  disabled={s.id === "ai" && checkingAiProvider}
                  className={cn(
                    "rounded-2xl border-[1.5px] p-5 text-left transition-all",
                    sel
                      ? "border-primary bg-primary-tint/50 shadow-primary"
                      : "border-line bg-white hover:border-primary/40",
                  )}
                >
                  <div className="flex items-center gap-2.5 mb-2">
                    <span
                      className={cn(
                        "w-5 h-5 rounded-full border-2 flex items-center justify-center transition-colors",
                        sel ? "border-primary bg-primary" : "border-line",
                      )}
                    >
                      {sel && (
                        <Check size={12} strokeWidth={3.5} className="text-white" />
                      )}
                    </span>
                    {s.id !== "local" && (
                      <Sparkles size={15} className="text-primary" />
                    )}
                    <span className="font-bold text-[15px]">{s.name}</span>
                  </div>
                  <div className="text-ink-soft text-[13px] leading-relaxed">
                    {s.desc}
                  </div>
                  {s.id !== "local" && !s.ready && s.id !== "ai" && (
                    <div className="text-warn text-xs mt-2 font-bold">
                      还没配置，去设置里配好再用
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        )}

        {wiz.source === "local" && (
          <div className="mt-7">
            <div className="flex items-center justify-between mb-3.5">
              <div className="font-bold text-[15px]">
                从素材库挑{" "}
                <span className="text-ink-mute font-normal text-[13px]">
                  （已选 {wiz.materialIds.length}）
                </span>
              </div>
              <div className="flex gap-2.5">
                <Button size="sm" onClick={() => setModalOpen(true)}>
                  <ImagePlus size={15} />
                  添加素材
                </Button>
                <input
                  ref={fileRef}
                  type="file"
                  accept="video/*,image/*"
                  multiple
                  className="hidden"
                  onChange={(e) => upload(e.target.files)}
                />
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => fileRef.current?.click()}
                  disabled={uploading}
                >
                  <Upload size={15} />
                  {uploading ? "上传中…" : "从电脑上传"}
                </Button>
              </div>
            </div>
            {uploadError && (
              <div className="text-red-600 text-sm mt-2 font-bold">⚠ {uploadError}</div>
            )}
            {uploadSuccess && (
              <div className="text-green-600 text-sm mt-2 font-bold">✓ {uploadSuccess}</div>
            )}
            {materialsQ.isLoading ? (
              <div className="flex items-center gap-2 text-ink-mute text-sm py-6">
                <Loader2 className="animate-spin" size={16} />
                正在加载素材…
              </div>
            ) : (
              <div className="grid grid-cols-5 gap-3">
                {selectedOnes.map((m) => (
                    <CoverCard
                      key={m.id}
                      selected
                      onToggle={() => wiz.toggleMaterial(m.id)}
                      cover={mediaUrl(m.media_url)}
                      coverKind={m.kind}
                      coverThumb={m.kind === "video" ? mediaUrl(`/media/thumb/asset/${m.id}`) : undefined}
                      className="[&>div:first-child]:h-[104px]"
                    />
                  ))}
                <button
                  onClick={() => setModalOpen(true)}
                  className="rounded-2xl border-[1.5px] border-dashed border-line h-[104px] flex flex-col items-center justify-center gap-1 text-ink-mute hover:border-primary/50 hover:text-primary transition-colors"
                >
                  <span className="text-2xl leading-none">＋</span>
                  <span className="text-xs">添加素材</span>
                </button>
                {allMaterials.length === 0 && (
                  <div className="col-span-5 text-center text-ink-mute text-sm py-8 card">
                    素材库是空的，点「从电脑上传」加几段视频吧
                  </div>
                )}
              </div>
            )}
            <div className="hint">
              点卡片即选即用。一个都没选也不影响，AI 会自动配好。
            </div>
          </div>
        )}

        {wiz.source !== "local" && (
          <div className="mt-7 rounded-2xl bg-primary-tint/60 p-6 flex gap-4 items-start">
            <div className="w-11 h-11 rounded-[13px] bg-white flex items-center justify-center shrink-0 shadow-soft">
              <Sparkles className="text-primary" size={22} />
            </div>
            <div className="flex-1">
              <div className="font-bold text-[15px]">
                {sources.find((s) => s.id === wiz.source)?.name}
              </div>
              <div className="text-ink-soft text-[13.5px] mt-1.5 leading-relaxed">
                {wiz.source === "ai"
                  ? t("wizard.aiSourceNext")
                  : "做视频时按你的文案自动准备画面。想用自己的画面，随时可以切回「用我的素材」。"}
              </div>
              {wiz.source === "ai" && (
                <Button size="sm" variant="outline" className="mt-3" onClick={() => setAiConfigOpen(true)}>
                  {wiz.aiVideoProvider ? t("wizard.changeVideo") : t("wizard.configureVideo")}
                </Button>
              )}
            </div>
          </div>
        )}

        <MaterialModal
          open={modalOpen}
          selected={wiz.materialIds}
          onToggle={wiz.toggleMaterial}
          onClear={() => wiz.set({ materialIds: [] })}
          onClose={() => setModalOpen(false)}
        />
        {aiConfigOpen && (
          <AiVideoConfigModal
            selected={wiz.aiVideoProvider}
            onSelect={(id) => {
              wiz.set({ aiVideoProvider: id });
              setAiConfigOpen(false);
            }}
            onClose={() => setAiConfigOpen(false)}
          />
        )}
      </CardBody>
    </Card>
  );
}

/* ---------------- 第②步：想说什么 ---------------- */
function Step2() {
  const wiz = useWizard();
  const { t } = useI18n();
  const [writing, setWriting] = useState(false);
  const [error, setError] = useState("");
  const tonesQ = useQuery({
    queryKey: ["tone-presets"],
    queryFn: () => get<OptionItem[]>("/api/options/tone-presets"),
  });
  const tones = tonesQ.data ?? [];

  const writeScript = async () => {
    if (!wiz.subject.trim()) {
      setError("先说一句想做什么视频吧");
      return;
    }
    setWriting(true);
    setError("");
    try {
      // 只写文案（1 次 LLM 调用）；导演方案等终稿确认后再生成，避免手改文案后方案过时
      const data = await post<{ script: string }>("/api/script/write", {
        subject: wiz.subject,
        tone_preset: wiz.tonePreset,
        merchant_profile_id: wiz.merchantProfileId,
      });
      wiz.set({ script: data.script, directorPlan: null });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "文案没写出来，请稍后重试");
    } finally {
      setWriting(false);
    }
  };

  return (
    <Card>
      <CardBody>
        <div className="text-[19px] font-extrabold">这条视频想说什么？</div>
        <div className="hint mb-5">
          {wiz.source === "ai"
            ? t("wizard.aiScriptHint")
            : "用大白话写个大概意思就行，我来帮你写好全部文案。"}
        </div>

        <Textarea
          value={wiz.subject}
          onChange={(e) => wiz.set({ subject: e.target.value })}
          placeholder="例：给我们的装修公司做一条工地巡检宣传视频，突出安全和施工规范"
          rows={3}
        />

        <div className="flex items-center gap-3 mt-4 flex-wrap">
          <Button onClick={writeScript} disabled={writing}>
            {writing ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <Wand2 size={16} />
            )}
            {writing ? "正在写…" : "AI 帮我写好"}
          </Button>
          {tones.length > 0 && (
            <div className="flex gap-2 flex-wrap">
              {tones.map((tone) => (
                <button
                  key={tone.id}
                  onClick={() =>
                    wiz.set({ tonePreset: wiz.tonePreset === tone.id ? "" : tone.id })
                  }
                  className={cn(
                    "px-4 py-1.5 rounded-full text-[13px] border transition-colors",
                    wiz.tonePreset === tone.id
                      ? "bg-primary border-primary text-white font-bold"
                      : "border-line text-ink-soft hover:border-primary/40",
                  )}
                >
                  {tone.name}
                </button>
              ))}
            </div>
          )}
        </div>

        {wiz.script && (
          <div className="mt-6">
            <div className="text-sm font-bold mb-2">我的文案（可精修）</div>
            <Textarea
              value={wiz.script}
              onChange={(e) => wiz.set({ script: e.target.value })}
              rows={8}
            />
            <div className="hint">直接改，改完就按改好的出片。</div>
          </div>
        )}

        {error && (
          <div className="mt-4 rounded-xl bg-red-50 text-red-600 text-sm px-4 py-3">
            {error}
          </div>
        )}
      </CardBody>
    </Card>
  );
}

/* ---------------- 背景音乐选择 ---------------- */
interface BgmItem {
  name: string;
  label: string;
  sub: string;
  builtin: boolean;
}

function BgmPicker() {
  const wiz = useWizard();
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const qc = useQueryClient();

  const bgmQ = useQuery({
    queryKey: ["bgm"],
    queryFn: () => get<BgmItem[]>("/api/bgm"),
  });
  const items = bgmQ.data ?? [];
  const mine = items.filter((i) => !i.builtin);

  const upload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploading(true);
    setError("");
    try {
      const form = new FormData();
      form.append("file", files[0]);
      const data = await postForm<{ name: string }>("/api/bgm/upload", form);
      await qc.invalidateQueries({ queryKey: ["bgm"] });
      wiz.set({ bgmMode: "custom", bgmFile: data.name });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "上传失败，请稍后重试");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const modes: Array<{ id: "random" | "custom" | "none"; name: string; desc: string }> = [
    { id: "random", name: "智能配乐", desc: "从内置曲库随机挑" },
    { id: "custom", name: "我的配乐", desc: "用我上传的音乐" },
    { id: "none", name: "无配乐", desc: "只留口播原声" },
  ];

  return (
    <div>
      <div className="text-[15px] font-extrabold mt-8 mb-3">背景音乐</div>
      <div className="grid grid-cols-3 gap-3">
        {modes.map((m) => {
          const sel = wiz.bgmMode === m.id;
          return (
            <button
              key={m.id}
              onClick={() => wiz.set({ bgmMode: m.id })}
              className={cn(
                "rounded-2xl border-[1.5px] p-4 flex items-center gap-3 text-left transition-all",
                sel
                  ? "border-primary bg-primary-tint/50 shadow-primary"
                  : "border-line bg-white hover:border-primary/40",
              )}
            >
              <div className="w-10 h-10 rounded-full bg-primary-tint flex items-center justify-center shrink-0">
                <Music size={18} className="text-primary" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="font-bold text-sm">{m.name}</div>
                <div className="text-ink-mute text-xs truncate">{m.desc}</div>
              </div>
              {sel && <Check size={16} strokeWidth={3} className="text-primary shrink-0" />}
            </button>
          );
        })}
      </div>

      {wiz.bgmMode === "custom" && (
        <div className="mt-3 rounded-2xl border-[1.5px] border-line bg-white p-4">
          {bgmQ.isLoading ? (
            <div className="text-ink-mute text-sm">正在加载…</div>
          ) : mine.length === 0 ? (
            <div className="text-sm text-ink-mute">
              还没上传过配乐，传一首你有版权的音乐吧。
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              {mine.map((b) => {
                const sel = wiz.bgmFile === b.name;
                return (
                  <button
                    key={b.name}
                    onClick={() => wiz.set({ bgmFile: b.name })}
                    className={cn(
                      "flex items-center gap-3 rounded-xl border px-3.5 py-2.5 text-left text-sm transition-all",
                      sel
                        ? "border-primary bg-primary-tint/50 font-bold"
                        : "border-line hover:border-primary/40",
                    )}
                  >
                    <Music size={15} className="text-primary shrink-0" />
                    <span className="flex-1 truncate">{b.label}</span>
                    {sel && <Check size={15} strokeWidth={3} className="text-primary shrink-0" />}
                  </button>
                );
              })}
            </div>
          )}
          <div className="mt-3">
            <input
              ref={fileRef}
              type="file"
              accept=".mp3,.m4a,.aac,.wav,.flac,.ogg,.opus"
              className="hidden"
              onChange={(e) => upload(e.target.files)}
            />
            <Button
              variant="outline"
              size="sm"
              onClick={() => fileRef.current?.click()}
              disabled={uploading}
            >
              {uploading ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <Upload size={14} />
              )}
              {uploading ? "上传中…" : "上传配乐"}
            </Button>
          </div>
          {error && <div className="mt-2 text-red-500 text-xs">{error}</div>}
        </div>
      )}

      {wiz.bgmMode !== "none" && (
        <div className="mt-3 flex items-center gap-3 text-sm">
          <Volume2 size={16} className="text-ink-mute shrink-0" />
          <span className="text-ink-mute shrink-0">音量</span>
          <input
            type="range"
            min={0}
            max={50}
            step={5}
            value={wiz.bgmVolume}
            onChange={(e) => wiz.set({ bgmVolume: Number(e.target.value) })}
            className="flex-1 accent-[#2563EB]"
          />
          <span className="w-10 text-right text-ink-soft font-bold">{wiz.bgmVolume}%</span>
        </div>
      )}
      <div className="hint">
        商用注意：内置配乐版权未定，正式商用建议上传自己有版权的音乐。
      </div>
    </div>
  );
}

/* ---------------- 克隆声音卡片（向导第③步） ---------------- */
function CloneVoiceCard() {
  const wiz = useWizard();
  const qc = useQueryClient();
  const [studioOpen, setStudioOpen] = useState(false);
  const q = useQuery({
    queryKey: ["cloned-voices"],
    queryFn: () => get<{ items: Array<{ id: string; name: string }> }>("/api/voices/cloned"),
  });
  const items = q.data?.items ?? [];
  const selectedId = wiz.voiceName.startsWith("clone:") ? wiz.voiceName.slice(6) : "";
  const selected = items.find((c) => c.id === selectedId);

  // 克隆完成：关弹窗、刷新列表、自动选中新声音
  const handleCloned = (voiceId: string) => {
    setStudioOpen(false);
    qc.invalidateQueries({ queryKey: ["cloned-voices"] });
    wiz.set({ voiceName: `clone:${voiceId}` });
  };

  // 没选克隆声音时，只给一个"我的声音"入口卡
  if (!selectedId) {
    return (
      <>
        <button
          onClick={() => setStudioOpen(true)}
          className="w-full mb-3 rounded-2xl border-[1.5px] border-dashed border-line p-4 flex items-center gap-3 text-left transition-all bg-white hover:border-primary/50"
        >
          <div className="w-10 h-10 rounded-full bg-primary-tint flex items-center justify-center shrink-0">
            <Mic size={18} className="text-primary" />
          </div>
          <div className="flex-1 min-w-0">
            <div className="font-bold text-sm">我的声音</div>
            <div className="text-ink-mute text-xs truncate">录 10~30 秒，克隆你自己的声音配音</div>
          </div>
        </button>
        {studioOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <div className="absolute inset-0 bg-black/50" onClick={() => setStudioOpen(false)} />
            <div className="relative bg-white rounded-2xl max-w-2xl w-full max-h-[90vh] overflow-y-auto p-6">
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-bold text-lg">我的声音</h3>
                <button
                  onClick={() => setStudioOpen(false)}
                  className="w-8 h-8 rounded-full hover:bg-gray-100 flex items-center justify-center text-xl"
                >
                  ×
                </button>
              </div>
              <CloneStudio onCloned={handleCloned} />
            </div>
          </div>
        )}
      </>
    );
  }

  return (
    <button
      onClick={() => wiz.set({ voiceName: "" })}
      className="w-full mb-3 rounded-2xl border-[1.5px] p-4 flex items-center gap-3 text-left transition-all border-primary bg-primary-tint/50 shadow-primary"
    >
      <div className="w-10 h-10 rounded-full bg-primary-tint flex items-center justify-center shrink-0">
        <Mic size={18} className="text-primary" />
      </div>
      <div className="flex-1 min-w-0">
        <div className="font-bold text-sm">{selected?.name ?? "我的声音"}</div>
        <div className="text-ink-mute text-xs truncate">克隆声音 · 再点一次换回普通音色</div>
      </div>
      <Check size={16} strokeWidth={3} className="text-primary shrink-0" />
    </button>
  );
}

/* ---------------- 第③步：套什么包装 ---------------- */
function Step3() {
  const wiz = useWizard();
  const { t } = useI18n();
  // 音色页设的默认声音，在这里自动带上
  useEffect(() => {
    if (wiz.source !== "ai" && !wiz.voiceName) {
      const d = localStorage.getItem("inzir.defaultVoice");
      if (d) wiz.set({ voiceName: d });
    }
    // 只在进入时带一次
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const [voiceModalOpen, setVoiceModalOpen] = useState(false);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [loadingId, setLoadingId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const packagingQ = useQuery({
    queryKey: ["packaging"],
    queryFn: () => get<OptionItem[]>("/api/options/packaging"),
    enabled: wiz.source !== "ai",
  });
  const creativeModesQ = useQuery({
    queryKey: ["creative-modes"],
    queryFn: () => get<OptionItem[]>("/api/options/creative-modes"),
    enabled: wiz.source === "ai",
  });
  useEffect(() => {
    if (wiz.source === "ai" && !wiz.creativeModeId && creativeModesQ.data?.length) {
      wiz.set({ creativeModeId: creativeModesQ.data[0].id });
    }
  }, [wiz.source, wiz.creativeModeId, creativeModesQ.data]);
  const voicesQ = useQuery({
    queryKey: ["voices"],
    queryFn: () => get<Voice[]>("/api/voices"),
    enabled: wiz.source !== "ai",
  });

  const packaging = packagingQ.data ?? [];
  const voices = (voicesQ.data ?? []).slice(0, 6);

  const stopPreview = () => {
    audioRef.current?.pause();
    audioRef.current = null;
    setPlayingId(null);
  };

  const togglePreview = async (id: string) => {
    if (playingId === id) {
      stopPreview();
      return;
    }
    stopPreview();
    setLoadingId(id);
    try {
      // ①② 出厂样本 + 指纹缓存；404 则 ③ 即时合成兜底（与 Voice 页一致）
      let audioUrl: string;
      const r = await fetch(`${API_BASE}/api/voices/${encodeURIComponent(id)}/sample`);
      if (r.ok) {
        const blob = await r.blob();
        audioUrl = URL.createObjectURL(blob);
      } else {
        const data = await post<{ audio_url: string }>(
          `/api/voices/${encodeURIComponent(id)}/preview`,
          { mode: "sample" },
        );
        audioUrl = `${API_BASE}${data.audio_url}`;
      }
      const a = new Audio(audioUrl);
      a.onended = () => {
        setPlayingId(null);
        if (audioUrl.startsWith("blob:")) URL.revokeObjectURL(audioUrl);
      };
      audioRef.current = a;
      setPlayingId(id);
      await a.play();
    } catch (e) {
      alert(e instanceof Error ? e.message : "试听失败");
    } finally {
      setLoadingId(null);
    }
  };

  return (
    <>
    <Card>
      <CardBody>
        {wiz.source !== "ai" && <>
        <div className="text-[19px] font-extrabold">想套个现成的包装吗？（可选）</div>
        <div className="hint mb-5">
          选了模板，字幕、配音、节奏就照模板来，不用再设置。点卡片就选中。
        </div>

        {packagingQ.isLoading ? (
          <div className="flex items-center gap-2 text-ink-mute text-sm py-6">
            <Loader2 className="animate-spin" size={16} />
            正在加载…
          </div>
        ) : (
          <div className="grid grid-cols-4 gap-3.5">
            {packaging.map((p) => {
              const sel = wiz.packagingTemplate === p.id;
              return (
                <button
                  key={p.id}
                  onClick={() => wiz.set({ packagingTemplate: p.id })}
                  className={cn(
                    "card overflow-hidden text-left transition-all hover:-translate-y-1 relative",
                    sel
                      ? "ring-2 ring-primary ring-offset-2 ring-offset-canvas"
                      : "border-[1.5px] border-transparent hover:border-primary/30",
                  )}
                >
                  <div
                    className="h-[92px] bg-cover bg-center bg-primary-tint/60 flex items-center justify-center"
                    style={
                      p.cover_url
                        ? { backgroundImage: `url(${mediaUrl(p.cover_url)})` }
                        : undefined
                    }
                  >
                    {!p.cover_url && (
                      <Sparkles className="text-primary/50" size={26} />
                    )}
                  </div>
                  {sel && (
                    <div className="absolute top-2 right-2 w-6 h-6 rounded-full bg-primary flex items-center justify-center shadow-primary">
                      <Check size={14} strokeWidth={3} className="text-white" />
                    </div>
                  )}
                  <div className="p-3.5">
                    <div className="text-sm font-bold">{p.name}</div>
                    {p.desc && (
                      <div className="text-ink-mute text-xs mt-1 line-clamp-2">
                        {p.desc}
                      </div>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        )}

        </>}
        {wiz.source === "ai" && (
          <div>
            <div className="text-[19px] font-extrabold">{t("wizard.aiStyleTitle")}</div>
            <div className="hint mt-2">{t("wizard.aiStyleHint")}</div>
            <div className="grid grid-cols-2 gap-3 mt-5">
              {(creativeModesQ.data ?? []).map((mode) => (
                <button key={mode.id} type="button"
                  onClick={() => wiz.set({ creativeModeId: mode.id })}
                  className={cn("rounded-2xl border-[1.5px] p-4 text-left transition-all",
                    wiz.creativeModeId === mode.id
                      ? "border-primary bg-primary-tint/50 shadow-primary"
                      : "border-line bg-white hover:border-primary/40")}
                >
                  <div className="font-bold text-sm">{mode.name}</div>
                  <div className="text-ink-mute text-xs mt-1">{mode.desc}</div>
                </button>
              ))}
            </div>
          </div>
        )}

        {wiz.source !== "ai" && <>
        <div className="text-[15px] font-extrabold mt-8 mb-3">用谁的声音念？</div>
        <CloneVoiceCard />
        {voicesQ.isLoading ? (
          <div className="text-ink-mute text-sm">正在加载…</div>
        ) : (
          <div className="grid grid-cols-3 gap-3">
            {voices.map((v) => {
              const sel = wiz.voiceName === v.id;
              return (
                <button
                  key={v.id}
                  onClick={() => wiz.set({ voiceName: sel ? "" : v.id })}
                  className={cn(
                    "rounded-2xl border-[1.5px] p-4 flex items-center gap-3 text-left transition-all",
                    sel
                      ? "border-primary bg-primary-tint/50 shadow-primary"
                      : "border-line bg-white hover:border-primary/40",
                  )}
                >
                  {(() => {
                    const av = voiceAvatar(v.id);
                    return av ? (
                      <img
                        src={av}
                        alt=""
                        className="w-10 h-10 rounded-full object-cover shrink-0"
                      />
                    ) : (
                      <span className="w-10 h-10 rounded-full bg-primary-tint flex items-center justify-center shrink-0">
                        <Mic size={18} className="text-primary" />
                      </span>
                    );
                  })()}
                  <div className="flex-1 min-w-0">
                    <div className="font-bold text-sm">{voiceNickname(v.name)}</div>
                    <div className="text-ink-mute text-xs truncate">{v.note}</div>
                  </div>
                  <span
                    role="button"
                    tabIndex={0}
                    onClick={(e) => {
                      e.stopPropagation();
                      togglePreview(v.id);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.stopPropagation();
                        togglePreview(v.id);
                      }
                    }}
                    className="w-8 h-8 rounded-full bg-primary-tint flex items-center justify-center shrink-0 hover:bg-primary/20"
                    title="试听"
                  >
                    {loadingId === v.id ? (
                      <Loader2 size={15} className="animate-spin text-primary" />
                    ) : playingId === v.id ? (
                      <Square size={14} className="text-primary" />
                    ) : (
                      <Play size={14} className="text-primary ml-0.5" />
                    )}
                  </span>
                  {sel && (
                    <Check size={16} strokeWidth={3} className="text-primary shrink-0" />
                  )}
                </button>
              );
            })}
            <button
              onClick={() => setVoiceModalOpen(true)}
              className="rounded-2xl border-[1.5px] border-dashed border-line p-4 flex items-center gap-3 text-left transition-all bg-white hover:border-primary/50"
            >
              <div className="w-10 h-10 rounded-full bg-primary-tint flex items-center justify-center shrink-0">
                <Plus size={18} className="text-primary" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="font-bold text-sm">更多音色</div>
                <div className="text-ink-mute text-xs truncate">去音色库挑</div>
              </div>
            </button>
          </div>
        )}
        <div className="hint">{t("wizard.autoVoiceHint")}</div>

        <BgmPicker />
        </>}
      </CardBody>
    </Card>
    {voiceModalOpen && (
      <VoicePickerModal
        voices={(voicesQ.data ?? []).map((v: any) => ({
          id: v.id,
          name: v.name,
          note: v.note,
          has_sample: v.has_sample,
          needs_azure_key: v.needs_azure_key,
        }))}
        selectedId={wiz.voiceName}
        onSelect={(id) => wiz.set({ voiceName: id })}
        onClose={() => setVoiceModalOpen(false)}
      />
    )}
    </>
  );
}

/* ---------------- 第④步：确认出片 ---------------- */
function Step4() {
  const wiz = useWizard();
  const { t } = useI18n();
  const nav = useNavigate();
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [polishing, setPolishing] = useState(false);
  const [polishError, setPolishError] = useState("");
  const [paidConfirmed, setPaidConfirmed] = useState(false);
  const [aiResolution, setAiResolution] = useState<"768P" | "2K">("768P");

  // AI 优化文案：调引擎的 polish（任务管线"精写"同款），回填文案框；
  // 提交任务时导演方案会自动同步成优化后的句子，画面指导尽量保留。
  const polishScript = async () => {
    if (!wiz.script.trim() || polishing) return;
    setPolishing(true);
    setPolishError("");
    try {
      const data = await post<{ script: string }>("/api/script/polish", {
        subject: wiz.subject,
        script: wiz.script,
      });
      wiz.set({ script: data.script });
    } catch (e) {
      setPolishError(e instanceof ApiError ? e.message : "优化失败，请稍后重试");
    } finally {
      setPolishing(false);
    }
  };

  const sourcesQ = useQuery({
    queryKey: ["video-sources"],
    queryFn: () => get<VideoSource[]>("/api/options/video-sources"),
  });
  const packagingQ = useQuery({
    queryKey: ["packaging"],
    queryFn: () => get<OptionItem[]>("/api/options/packaging"),
    enabled: wiz.source !== "ai",
  });
  const providersQ = useQuery({
    queryKey: ["video-providers"],
    queryFn: () => get<VideoProvider[]>("/api/settings/video-providers"),
    enabled: wiz.source === "ai",
  });
  const creativeModesQ = useQuery({
    queryKey: ["creative-modes"],
    queryFn: () => get<OptionItem[]>("/api/options/creative-modes"),
    enabled: wiz.source === "ai",
  });
  useEffect(() => {
    if (wiz.source === "ai" && !wiz.creativeModeId && creativeModesQ.data?.length) {
      wiz.set({ creativeModeId: creativeModesQ.data[0].id });
    }
  }, [wiz.source, wiz.creativeModeId, creativeModesQ.data]);
  const voicesQ = useQuery({
    queryKey: ["voices"],
    queryFn: () => get<Voice[]>("/api/voices"),
    enabled: wiz.source !== "ai",
  });
  const clonesQ = useQuery({
    queryKey: ["cloned-voices"],
    queryFn: () => get<{ items: Array<{ id: string; name: string }> }>("/api/voices/cloned"),
    enabled: wiz.source !== "ai",
  });
  const quoteQ = useQuery({
    queryKey: ["quote", wiz.subject, wiz.script, wiz.source, wiz.aiVideoProvider, wiz.creativeModeId, wiz.videoCount, aiResolution],
    queryFn: () =>
      post<AiQuote>("/api/quote/ai", {
        subject: wiz.subject,
        script: wiz.script,
        source: wiz.aiVideoProvider || wiz.source,
        creative_mode_id: wiz.creativeModeId,
        video_count: wiz.videoCount,
        resolution: aiResolution,
      }),
    enabled: wiz.source === "ai" && !!wiz.script.trim() && !!wiz.creativeModeId,
    retry: false,
    refetchOnWindowFocus: false,
  });
  useEffect(() => { setPaidConfirmed(false); }, [quoteQ.data?.quote_id]);

  const sourceName =
    sourcesQ.data?.find((s) => s.id === wiz.source)?.name ?? "";
  const packagingName =
    packagingQ.data?.find((p) => p.id === wiz.packagingTemplate)?.name ?? "";
  const voiceName =
    voicesQ.data?.find((v) => v.id === wiz.voiceName)?.name ?? "默认声音";
  const cloneName = clonesQ.data?.items.find(
    (c) => `clone:${c.id}` === wiz.voiceName,
  )?.name;
  const voiceLabel = wiz.source === "ai" ? t("wizard.autoVoiceLabel") : cloneName ? `${cloneName}（我的声音）` : wiz.voiceName ? voiceName : t("wizard.autoVoiceLabel");
  const bgmName =
    wiz.bgmMode === "none"
      ? "无配乐"
      : wiz.bgmMode === "custom"
        ? "我的配乐"
        : "智能配乐";

  const rows: Array<[string, string]> = [
    ["画面", wiz.source === "local" ? `我的素材 · ${wiz.materialIds.length} 条` : wiz.source === "ai" ? (providersQ.data?.find((p) => p.id === wiz.aiVideoProvider)?.name || sourceName) : sourceName],
    ["主题", wiz.subject || "（未填）"],
    [wiz.source === "ai" ? "创作类型" : "包装", wiz.source === "ai" ? (creativeModesQ.data?.find((m) => m.id === wiz.creativeModeId)?.name || "待选择") : (packagingName || "智能推荐")],
    ["声音", voiceLabel],
    ["配乐", wiz.source === "ai" ? "智能配乐" : bgmName],
    ["预计时长", wiz.source === "ai" && quoteQ.data ? `画面约 ${quoteQ.data.estimated_seconds} 秒` : "大约 30 秒"],
  ];

  const submit = async () => {
    if (wiz.source === "ai" && (!quoteQ.data?.charge_available || !quoteQ.data.quote_id || !paidConfirmed)) {
      setError(t("wizard.videoSetupRequired"));
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      // 直接提交，导演方案由后端在任务线程里用终稿生成（不阻塞前端）
      const isCloneVoice = wiz.voiceName.startsWith("clone:");
      const data = await post<{ task_id: string }>("/api/tasks", {
        subject: wiz.subject,
        script: wiz.script,
        video_source: wiz.source === "ai" ? (wiz.aiVideoProvider || "ai") : wiz.source,
        material_ids: wiz.materialIds,
        packaging_template: wiz.source === "ai" ? "auto" : wiz.packagingTemplate,
        style_pack_id: null,
        creative_mode_id: wiz.creativeModeId,
        voice_name: wiz.source === "ai" || isCloneVoice ? "" : wiz.voiceName,
        clone_voice_id: wiz.source !== "ai" && isCloneVoice ? wiz.voiceName.slice(6) : "",
        video_count: wiz.videoCount,
        tone_preset: wiz.tonePreset,
        merchant_profile_id: wiz.merchantProfileId,
        director_plan: null,
        bgm_mode: wiz.source === "ai" ? "random" : wiz.bgmMode,
        bgm_file: wiz.source === "ai" ? "" : wiz.bgmFile,
        bgm_volume: wiz.source === "ai" ? 0.15 : wiz.bgmVolume / 100,
        paid_quote_id: wiz.source === "ai" ? quoteQ.data?.quote_id : "",
        confirm_paid_generation: wiz.source === "ai" && paidConfirmed,
        ai_resolution: aiResolution,
      });
      wiz.set({ taskId: data.task_id });
      nav(`/progress/${data.task_id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "提交失败，请稍后重试");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card>
      <CardBody>
        <div className="text-[19px] font-extrabold">看一眼，没问题就开始</div>
        <div className="hint mb-5">
          这些就是会用到的全部内容，想改哪项点上方步骤回去。
        </div>

        <div>
          {rows.map(([k, v]) => (
            <div
              key={k}
              className="flex py-3 border-b border-line/70 text-[14.5px]"
            >
              <span className="w-20 shrink-0 text-ink-mute">{k}</span>
              <span className="font-bold truncate">{v}</span>
            </div>
          ))}
        </div>

        {wiz.script ? (
          <div className="mt-5 rounded-2xl bg-canvas p-5">
            <div className="flex items-center justify-between mb-2">
              <div className="text-sm font-bold">文案定稿</div>
              <Button
                variant="outline"
                size="sm"
                onClick={polishScript}
                disabled={polishing || !wiz.script.trim()}
              >
                {polishing ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : (
                  <Wand2 size={14} />
                )}
                {polishing ? "优化中…" : "AI 优化一下"}
              </Button>
            </div>
            <Textarea
              value={wiz.script}
              onChange={(e) => wiz.set({ script: e.target.value })}
              rows={7}
              className="!bg-white"
            />
            <div className="hint !mt-2">
              这就是成片的全部口播：直接改，改完点下面开始生成；AI 优化会润色一版，不断句意。
            </div>
            {polishError && (
              <div className="mt-2 text-red-500 text-xs">{polishError}</div>
            )}
          </div>
        ) : (
          <div className="mt-5 rounded-2xl bg-canvas p-5 text-sm text-ink-mute">
            还没写文案，点上方第②步回去写一条吧。
          </div>
        )}

        {wiz.source !== "ai" && <>
        <div className="text-sm font-bold mt-7 mb-2.5">想做几个版本？</div>
        <div className="flex gap-2.5">
          {[1, 3, 5].map((n) => (
            <button
              key={n}
              onClick={() => wiz.set({ videoCount: n })}
              className={cn(
                "px-5 py-2 rounded-full text-sm border transition-colors",
                wiz.videoCount === n
                  ? "bg-primary border-primary text-white font-bold"
                  : "border-line text-ink-soft hover:border-primary/40",
              )}
            >
              {n === 1 ? "1 个版本" : `${n} 个版本（不同文案+模板，挑一条）`}
            </button>
          ))}
        </div>
        </>}

        {wiz.source === "ai" && quoteQ.data && (
          <div className="mt-6 rounded-2xl border-[1.5px] border-primary/25 bg-primary-tint/40 p-5">
            <div className="font-bold text-[15px]">生成前确认费用</div>
            {wiz.aiVideoProvider === "metaso_minimax" && (
              <div className="mt-3 flex items-center gap-2 text-sm">
                <span>画面清晰度</span>
                {(["768P", "2K"] as const).map((resolution) => (
                  <button key={resolution} type="button" onClick={() => setAiResolution(resolution)}
                    className={cn("rounded-full border px-3 py-1", aiResolution === resolution ? "border-primary bg-primary text-white" : "border-line bg-white text-ink-soft")}>
                    {resolution}
                  </button>
                ))}
              </div>
            )}
            <div className="text-sm mt-2">预计 {quoteQ.data.shots} 个镜头，约 {quoteQ.data.estimated_seconds} 秒画面。</div>
            {quoteQ.data.charge_available ? <>
              <div className="text-sm mt-2">{quoteQ.data.resolution}：预计约 {quoteQ.data.estimated_credits} {quoteQ.data.currency}；按每镜最长 15 秒计算，上限约 {quoteQ.data.max_credits} {quoteQ.data.currency}。</div>
              <label className="flex items-start gap-2 mt-4 text-sm cursor-pointer">
                <input type="checkbox" checked={paidConfirmed} onChange={(e) => setPaidConfirmed(e.target.checked)} />
                我已看过用量和积分预估，确认使用自己的画面服务余额生成这条视频
              </label>
            </> : <div className="text-red-600 text-sm mt-2">{quoteQ.data.note}</div>}
            <div className="hint !mt-2">{quoteQ.data.note}</div>
          </div>
        )}
        {wiz.source === "ai" && quoteQ.isError && (
          <div className="mt-4 text-sm text-red-600">{t("wizard.videoSetupHint")}</div>
        )}

        {error && (
          <div className="mt-5 rounded-xl bg-red-50 text-red-600 text-sm px-4 py-3">
            {error}
          </div>
        )}

        <div className="mt-7">
          <Button size="lg" onClick={submit} disabled={submitting || (wiz.source === "ai" && (!quoteQ.data?.charge_available || !paidConfirmed))}>
            {submitting ? (
              <Loader2 size={18} className="animate-spin" />
            ) : (
              <Sparkles size={18} />
            )}
            {submitting ? "正在提交…" : "确认文案，开始生成"}
          </Button>
          <div className="text-center mt-3.5 text-[13px] text-ink-mute">
            文案、字幕、配乐想自己细调？{" "}
            <button type="button" onClick={() => wiz.set({ step: 3 })} className="text-primary font-bold hover:underline">
              去精细剪辑 →
            </button>
          </div>
          <div className="hint text-center">
            制作过程可以放后台，做好了会提醒你。
          </div>
        </div>
      </CardBody>
    </Card>
  );
}

/* ---------------- 向导外壳 ---------------- */
export function Wizard() {
  const { t } = useI18n();
  const wiz = useWizard();
  const steps = [
    { key: "s1", label: t("wizard.step1") },
    { key: "s2", label: t("wizard.step2") },
    { key: "s3", label: wiz.source === "ai" ? t("wizard.aiStep3") : t("wizard.step3") },
    { key: "s4", label: t("wizard.step4") },
  ];

  const summary = [
    wiz.source === "local"
      ? `画面：我的素材 ${wiz.materialIds.length} 条`
      : `画面：${wiz.source === "stock" ? "AI 自动配" : "AI 生成"}`,
    wiz.subject ? `主题：${wiz.subject.slice(0, 12)}` : null,
    wiz.source !== "ai" && wiz.packagingTemplate && wiz.packagingTemplate !== "auto"
      ? `包装：${wiz.packagingTemplate}`
      : null,
    wiz.source !== "ai" && wiz.voiceName ? `声音：${wiz.voiceName}` : null,
  ].filter(Boolean);

  const canNext =
    wiz.step === 2
      ? (wiz.source === "ai" ? Boolean(wiz.script.trim()) : Boolean(wiz.subject.trim() || wiz.script.trim()))
      : wiz.step !== 3 || wiz.source !== "ai" || Boolean(wiz.creativeModeId);

  return (
    <div>
      <div className="page-title">{t("wizard.title")}</div>
      <div className="page-sub">{t("wizard.sub")}</div>

      <Stepper
        steps={steps}
        current={wiz.step}
        onGo={(n) => wiz.set({ step: n })}
      />

      {summary.length > 0 && (
        <div className="flex gap-2 mb-5 flex-wrap">
          {summary.map((s) => (
            <span
              key={s}
              className="inline-flex items-center bg-canvas text-ink-soft rounded-full px-4 py-1.5 text-[13px]"
            >
              {s}
            </span>
          ))}
        </div>
      )}

      {wiz.step === 1 && <Step1 />}
      {wiz.step === 2 && <Step2 />}
      {wiz.step === 3 && <Step3 />}
      {wiz.step === 4 && <Step4 />}

      {wiz.step < 4 && (
        <div className="flex justify-between mt-6">
          <Button
            variant="outline"
            disabled={wiz.step === 1}
            onClick={() => wiz.set({ step: wiz.step - 1 })}
          >
            ← {t("wizard.prev")}
          </Button>
          <div className="flex flex-col items-end gap-1.5">
            {!canNext && (
              <span className="text-red-500 text-xs">{wiz.source === "ai" && wiz.step === 3 ? t("wizard.aiModeRequired") : wiz.source === "ai" ? t("wizard.aiScriptRequired") : "先说一句想做什么视频吧"}</span>
            )}
            <Button
              disabled={!canNext}
              onClick={() => wiz.set({ step: wiz.step + 1 })}
            >
              {t("wizard.next")}：{steps[wiz.step].label} →
            </Button>
          </div>
        </div>
      )}
      {wiz.step === 4 && (
        <div className="flex justify-start mt-6">
          <Button variant="outline" onClick={() => wiz.set({ step: 3 })}>
            ← {t("wizard.prev")}
          </Button>
        </div>
      )}
    </div>
  );
}
