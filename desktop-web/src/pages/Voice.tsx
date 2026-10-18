import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  Crown,
  Loader2,
  Mic,
  Pause,
  Play,
  Plus,
  Square,
  Trash2,
  Upload,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { Card, CardBody } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { API_BASE, ApiError, del, get, post, postForm } from "../lib/api";
import { voiceAvatar, voiceNickname } from "../lib/voiceMeta";
import { cn } from "../lib/utils";

interface Voice {
  id: string;
  name: string;
  note: string;
  is_v2: boolean;
  has_sample: boolean;
  needs_azure_key: boolean;
}

interface CloneVoice {
  id: string;
  name: string;
  duration: number | null;
}

const DEFAULT_VOICE_KEY = "inzir.defaultVoice";

/** 试听：服务端三层——①出厂预生成（resource/voice_samples）②指纹缓存 ③即时合成。 */
async function fetchPreviewUrl(voiceId: string, mode: "sample" | "full" = "sample", text?: string): Promise<{ url: string; costHint: string }> {
  if (mode === "sample") {
    // ①② 出厂预生成 + 指纹缓存（后端 /sample 接口内按序查找）
    const sample = await fetch(`${API_BASE}/api/voices/${encodeURIComponent(voiceId)}/sample`);
    if (sample.ok) return { url: sample.url, costHint: "" };
  }
  // ③④ 即时合成（短句/完整）
  const data = await post<{ audio_url: string; cost_hint: string }>(
    `/api/voices/${encodeURIComponent(voiceId)}/preview`,
    mode === "full" ? { mode: "full", text } : { mode: "sample" },
  );
  return { url: `${API_BASE}${data.audio_url}`, costHint: data.cost_hint || "" };
}

function usePreviewPlayer() {
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [loadingId, setLoadingId] = useState<string | null>(null);
  const [errorId, setErrorId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    const audio = new Audio();
    audioRef.current = audio;
    const onEnd = () => setPlayingId(null);
    audio.addEventListener("ended", onEnd);
    audio.addEventListener("pause", onEnd);
    return () => {
      audio.removeEventListener("ended", onEnd);
      audio.removeEventListener("pause", onEnd);
      audio.pause();
    };
  }, []);

  const toggle = async (id: string, urlFor: (id: string) => Promise<{ url: string; costHint: string } | string>) => {
    const audio = audioRef.current;
    if (!audio) return;
    if (playingId === id) {
      audio.pause();
      return;
    }
    setLoadingId(id);
    setErrorId(null);
    setErrorMsg("");
    try {
      const result = await urlFor(id);
      const url = typeof result === "string" ? result : result.url;
      audio.src = url;
      await audio.play();
      setPlayingId(id);
    } catch (e) {
      // 试听失败给提示，不再静默（之前用户只听到"没声音"）
      setErrorId(id);
      setErrorMsg(e instanceof ApiError ? e.message : "试听失败，检查网络后重试");
      window.setTimeout(() => setErrorId((cur) => (cur === id ? null : cur)), 5000);
    } finally {
      setLoadingId(null);
    }
  };

  return { playingId, loadingId, errorId, errorMsg, toggle };
}

/* ---------------- 我的声音（克隆） ---------------- */
// 朗读提示文案：覆盖陈述/疑问/感叹语气，约 100 字（20~30 秒），声调覆盖全
const CLONE_SCRIPTS = [
  "你好，欢迎来到我的频道！今天天气不错，阳光明媚，微风轻拂，是个出门走走的好日子。你平时喜欢做什么呢？是看书、运动，还是和朋友一起聊天？我觉得啊，生活就是要多尝试、多体验，才能发现更多美好。好了，今天就先聊到这里，我们下次见！",
  "大家好，我是今天的主播。很高兴能在这里和大家见面，分享一些有意思的内容。你们有没有想过，时间过得真快啊，转眼又是一年。你最近过得怎么样？有没有什么新鲜事想和我分享？希望我的声音，能给你带来一天的好心情！",
  "嘿，朋友！猜猜我今天遇到了什么好事？早上出门的时候，看到路边的花全开了，香气扑鼻而来。对了，你吃早饭了吗？一定要好好吃饭，身体才是最重要的。加油！新的一天，让我们一起元气满满地开始吧！",
];

export function CloneStudio({ onCloned }: { onCloned?: (voiceId: string, name: string) => void }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [defaultVoice, setDefaultVoice] = useState(
    () => localStorage.getItem(DEFAULT_VOICE_KEY) ?? "",
  );
  const q = useQuery({
    queryKey: ["cloned-voices"],
    queryFn: () => get<{ items: CloneVoice[]; clone_configured: boolean; clone_provider?: string; clone_provider_label?: string }>("/api/voices/cloned"),
  });
  const items = q.data?.items ?? [];
  const configured = q.data?.clone_configured ?? false;
  const providerLabel = q.data?.clone_provider_label ?? "云端";

  // 录音
  const [recording, setRecording] = useState(false);
  const [recSeconds, setRecSeconds] = useState(0);
  const [recBlob, setRecBlob] = useState<Blob | null>(null);
  const [recError, setRecError] = useState("");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const timerRef = useRef<number | null>(null);
  // 朗读提示文案序号
  const [scriptIdx, setScriptIdx] = useState(0);

  // 上传/保存
  const fileRef = useRef<HTMLInputElement>(null);
  const [upFile, setUpFile] = useState<File | null>(null);
  // 试听 URL：文件变才重建，变旧时释放
  const previewUrl = useMemo(() => {
    const f = upFile ?? recBlob;
    return f ? URL.createObjectURL(f) : "";
  }, [upFile, recBlob]);
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  // 克隆分阶段状态（任务书 D-3：排队中→克隆中→完成）
  const [cloneStage, setCloneStage] = useState<string | null>(null);

  const { playingId, loadingId, toggle } = usePreviewPlayer();

  useEffect(() => {
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current);
      recorderRef.current?.stream.getTracks().forEach((t) => t.stop());
    };
  }, []);

  const startRecord = async () => {
    setRecError("");
    setRecBlob(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = MediaRecorder.isTypeSupported("audio/mp4")
        ? "audio/mp4"
        : MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : "";
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.push(e.data);
      };
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const type = rec.mimeType || "audio/webm";
        setRecBlob(new Blob(chunks, { type }));
      };
      recorderRef.current = rec;
      rec.start();
      setRecording(true);
      setRecSeconds(0);
      timerRef.current = window.setInterval(() => {
        setRecSeconds((s) => {
          if (s + 1 >= 30) stopRecord();
          return s + 1;
        });
      }, 1000);
    } catch {
      setRecError("麦克风打不开，请检查浏览器麦克风权限");
    }
  };

  const stopRecord = () => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    recorderRef.current?.stop();
    setRecording(false);
  };

  const save = async () => {
    const file = upFile ?? (recBlob ? new File([recBlob], `record.${recBlob.type.includes("mp4") ? "m4a" : "webm"}`, { type: recBlob.type }) : null);
    if (!file) {
      setSaveError("先录一段或上传一段声音");
      return;
    }
    if (!configured) {
      setSaveError("先去设置 → 声音引擎 → 声音克隆服务里填好口令");
      return;
    }
    // 付费铁律：云端合成按量计费，先确认再扣费
    if (!window.confirm(`开始克隆将调用 ${providerLabel} 云端服务（按量计费，约分/毛级），确定继续吗？`)) {
      return;
    }
    setSaving(true);
    setSaveError("");
    setCloneStage("正在把声音样本送上云…");
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("name", name.trim() || "我的声音");
      setCloneStage("云端克隆中，请稍候…");
      await postForm("/api/voices/cloned", form);
      setCloneStage("克隆完成，已加入「我的声音」");
      setUpFile(null);
      setRecBlob(null);
      const clonedName = name.trim() || "我的声音";
      setName("");
      if (fileRef.current) fileRef.current.value = "";
      qc.invalidateQueries({ queryKey: ["cloned-voices"] });
      // 弹窗模式：通知父组件克隆完成，由父组件决定后续（关弹窗/选中）
      if (onCloned) {
        // 取最新列表找到刚克隆的（按名称匹配）
        try {
          const list = await get<{ items: Array<{ id: string; name: string }> }>("/api/voices/cloned");
          const found = list.items.find((v) => v.name === clonedName);
          if (found) onCloned(found.id, found.name);
        } catch { /* 忽略，父组件会刷新列表 */ }
      }
    } catch (e) {
      setSaveError(e instanceof ApiError ? e.message : "克隆失败，请检查网络后重试");
      setCloneStage(null);
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id: string) => {
    if (!window.confirm("确定删除这个声音吗？")) return;
    try {
      await del(`/api/voices/cloned/${id}`);
      qc.invalidateQueries({ queryKey: ["cloned-voices"] });
      if (defaultVoice === `clone:${id}`) {
        localStorage.removeItem(DEFAULT_VOICE_KEY);
        setDefaultVoice("");
      }
    } catch {
      /* 忽略 */
    }
  };

  const choose = (id: string) => {
    const key = `clone:${id}`;
    const next = defaultVoice === key ? "" : key;
    setDefaultVoice(next);
    if (next) localStorage.setItem(DEFAULT_VOICE_KEY, next);
    else localStorage.removeItem(DEFAULT_VOICE_KEY);
  };

  const pendingFile = upFile ?? recBlob;

  return (
    <div className="mt-8">
      <div className="text-[15px] font-extrabold mb-3 flex items-center gap-2">
        <Mic size={16} className="text-primary" />
        我的声音
        <span className="text-[11px] font-bold text-ink-mute bg-canvas rounded-full px-2.5 py-0.5">
          克隆
        </span>
      </div>
      <Card>
        <CardBody>
          {!configured && (
            <div className="rounded-xl bg-amber-50 text-amber-700 text-[13px] px-4 py-3 mb-4 leading-relaxed">
              克隆走云端（{providerLabel}，成本约分/毛级），不占你电脑资源。
              需要先在设置 → 声音引擎 → 声音克隆服务里填好口令。
            </div>
          )}

          {/* 录音 / 上传 */}
          <div className="hint mb-2.5">点录音后如弹出系统提示，请允许使用麦克风——需要麦克风权限才能录你的声音。</div>
          {/* 朗读提示文案 */}
          <div className="rounded-2xl border-[1.5px] border-primary/30 bg-primary-tint/30 p-4 mb-3">
            <div className="flex items-center justify-between mb-1.5">
              <span className="text-[13px] font-bold text-primary">照着念这段话（约 20 秒）</span>
              <button
                onClick={() => setScriptIdx((i) => (i + 1) % CLONE_SCRIPTS.length)}
                className="text-xs text-primary underline"
              >
                换一段
              </button>
            </div>
            <div className="text-[14px] leading-relaxed text-ink">
              {CLONE_SCRIPTS[scriptIdx]}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            {!recording ? (
              <Button variant="outline" size="sm" onClick={startRecord}>
                <Mic size={14} />
                录一段（10~30 秒）
              </Button>
            ) : (
              <Button variant="outline" size="sm" onClick={stopRecord}>
                <Square size={14} />
                停止（{recSeconds}s）
              </Button>
            )}
            <input
              ref={fileRef}
              type="file"
              accept="audio/*,.wav,.mp3,.m4a,.aac,.ogg,.flac,.webm"
              className="hidden"
              onChange={(e) => {
                setUpFile(e.target.files?.[0] ?? null);
                setRecBlob(null);
              }}
            />
            <Button variant="outline" size="sm" onClick={() => fileRef.current?.click()}>
              <Upload size={14} />
              上传音频
            </Button>
            {pendingFile && (
              <span className="text-[13px] text-ink-soft">
                已就绪：{upFile ? upFile.name : `录音 ${recSeconds}s`}（{((pendingFile.size || 0) / 1024).toFixed(0)} KB）
              </span>
            )}
          </div>
          {/* 录音试听：先听听读得好不好，不满意重录 */}
          {pendingFile && previewUrl && (
            <div className="mt-2.5 flex items-center gap-2.5">
              <audio
                controls
                src={previewUrl}
                className="h-9 flex-1 max-w-[320px]"
              />
              <span className="text-xs text-ink-mute">先听一遍，读得不好点上面重录</span>
            </div>
          )}
          {recError && <div className="mt-2 text-red-500 text-xs">{recError}</div>}
          {recording && recSeconds < 10 && (
            <div className="hint mt-2">再录 {10 - recSeconds} 秒就够 10 秒了，读一段平时说话的内容效果最好。</div>
          )}

          {/* 命名 + 保存 */}
          <div className="flex gap-2.5 mt-4">
            <Input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="给这个声音起个名（例：我的声音）"
              className="flex-1"
            />
            <Button onClick={save} disabled={saving || !pendingFile}>
              {saving ? <Loader2 size={15} className="animate-spin" /> : <Plus size={15} />}
              开始克隆
            </Button>
          </div>
          {cloneStage && !saveError && (
            <div className="mt-2 text-primary text-xs flex items-center gap-1.5">
              <Loader2 size={13} className="animate-spin" />
              {cloneStage}
            </div>
          )}
          {saveError && <div className="mt-2 text-red-500 text-xs">{saveError}</div>}

          {/* 已克隆列表 */}

      {q.isLoading ? (
            <div className="flex items-center gap-2 text-ink-mute text-sm py-4">
              <Loader2 className="animate-spin" size={14} />
              正在加载…
            </div>
          ) : items.length > 0 ? (
            <div className="mt-4 flex flex-col gap-2">
              {items.map((c) => {
                const sel = defaultVoice === `clone:${c.id}`;
                const playing = playingId === `clone-audio:${c.id}`;
                const loading = loadingId === `clone-audio:${c.id}`;
                return (
                  <div
                    key={c.id}
                    className={cn(
                      "flex items-center gap-3 rounded-2xl border-[1.5px] p-3.5",
                      sel ? "border-primary bg-primary-tint/50" : "border-line bg-white",
                    )}
                  >
                    <div className="w-10 h-10 rounded-full bg-primary-tint flex items-center justify-center shrink-0">
                      <Mic size={17} className="text-primary" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="font-bold text-sm flex items-center gap-2">
                        {c.name}
                        {sel && (
                          <span className="text-[11px] text-primary bg-primary-tint rounded-full px-2 py-0.5 font-bold">
                            默认
                          </span>
                        )}
                      </div>
                      <div className="text-ink-mute text-xs mt-0.5">
                        {c.duration ? `约 ${Math.round(c.duration)} 秒样本` : "我的克隆声音"}
                      </div>
                    </div>
                    <button
                      onClick={() =>
                        toggle(`clone-audio:${c.id}`, () =>
                          Promise.resolve(
                            `${API_BASE}/api/voices/cloned/${c.id}/audio`,
                          ),
                        )
                      }
                      className="w-9 h-9 rounded-full border-[1.5px] border-line flex items-center justify-center hover:border-primary/50 shrink-0"
                      title="试听样本"
                    >
                      {loading ? (
                        <Loader2 size={15} className="animate-spin text-primary" />
                      ) : playing ? (
                        <Pause size={15} className="text-primary" />
                      ) : (
                        <Play size={15} className="text-primary" />
                      )}
                    </button>
                    <button
                      onClick={() => choose(c.id)}
                      className={cn(
                        "text-[13px] font-bold px-3.5 py-2 rounded-full shrink-0",
                        sel ? "bg-primary text-white" : "border-[1.5px] border-line hover:border-primary/50",
                      )}
                    >
                      {sel ? "已默认" : "设为默认"}
                    </button>
                    <button
                      onClick={() => remove(c.id)}
                      className="w-9 h-9 rounded-full flex items-center justify-center text-ink-mute hover:text-red-500 shrink-0"
                      title="删除"
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="hint mt-4">还没有克隆过声音。录 10~30 秒平时说话的内容，克隆出来最像。</div>
          )}

          {/* 更多克隆服务（预留） */}
          <div className="mt-5 pt-4 border-t border-line">
            <div className="text-[13px] font-bold text-ink-mute mb-2.5 flex items-center gap-1.5">
              <Crown size={14} />
              更多克隆服务
            </div>
            <div className="flex gap-2.5">
              <div className="flex-1 rounded-2xl border-[1.5px] border-line p-3.5">
                <div className="text-sm font-bold">{providerLabel}</div>
                <div className="text-[11px] text-green-600 mt-1">当前在用 · 分/毛级</div>
              </div>
              {["Fish Audio", "MiniMax"].map((p) => (
                <div
                  key={p}
                  className="flex-1 rounded-2xl border-[1.5px] border-dashed border-line p-3.5 text-center opacity-60"
                >
                  <div className="text-sm font-bold text-ink-mute">{p}</div>
                  <div className="text-[11px] text-ink-mute mt-1">备份档 · 即将开放</div>
                </div>
              ))}
            </div>
          </div>
        </CardBody>
      </Card>
      {!onCloned && (
        <div className="hint mt-2">
          设为默认后，做视频第③步会自动用这个声音。也可以点"用这个声音"直接去做视频。
          <button className="text-primary font-bold ml-1" onClick={() => nav("/create")}>
            去做视频
          </button>
        </div>
      )}
    </div>
  );
}

/**
 * 音色页：选一个默认声音，做视频时自动用它（存在本机）。
 */
export function VoicePage() {
  const [defaultVoice, setDefaultVoice] = useState(
    () => localStorage.getItem(DEFAULT_VOICE_KEY) ?? "",
  );
  const q = useQuery({
    queryKey: ["voices"],
    queryFn: () => get<Voice[]>("/api/voices"),
  });
  const voices = q.data ?? [];
  const { playingId, loadingId, errorId, errorMsg, toggle } = usePreviewPlayer();

  const choose = (id: string) => {
    const next = defaultVoice === id ? "" : id;
    setDefaultVoice(next);
    if (next) localStorage.setItem(DEFAULT_VOICE_KEY, next);
    else localStorage.removeItem(DEFAULT_VOICE_KEY);
  };

  return (
    <div>
      <PageHeader
        title="音色选择"
        sub="选一个默认声音，做视频时自动用它"
        backTo="/"
      />
      <CloneStudio />

      {q.isLoading ? (
        <div className="flex items-center gap-2 text-ink-mute text-sm py-16 justify-center">
          <Loader2 className="animate-spin" size={16} />
          正在加载…
        </div>
      ) : q.isError ? (
        <Card className="mt-5">
          <CardBody className="p-10 text-center text-sm">
            <div className="text-red-500">声音列表没加载出来，点重试或重启应用</div>
            <button
              className="mt-3 text-primary text-sm underline underline-offset-4"
              onClick={() => q.refetch()}
            >
              重试
            </button>
          </CardBody>
        </Card>
      ) : voices.length === 0 ? (
        <Card className="mt-5">
          <CardBody className="p-10 text-center text-ink-mute text-sm">
            暂时没有可选的声音
          </CardBody>
        </Card>
      ) : (
        <div className="grid grid-cols-2 gap-3.5 mt-5">
          {voices.map((v) => {
            const sel = defaultVoice === v.id;
            const playing = playingId === v.id;
            const loading = loadingId === v.id;
            const failed = errorId === v.id;
            return (
              <div
                key={v.id}
                className={cn(
                  "card p-5 flex items-center gap-4 text-left transition-all hover:-translate-y-0.5 relative",
                  sel
                    ? "ring-2 ring-primary ring-offset-2 ring-offset-canvas"
                    : "border-[1.5px] border-transparent hover:border-primary/30",
                  playing && "border-primary/50",
                )}
              >
                <button onClick={() => choose(v.id)} className="flex items-center gap-4 flex-1 min-w-0 text-left">
                  {(() => {
                    const av = voiceAvatar(v.id);
                    return av ? (
                      <img
                        src={av}
                        alt=""
                        className="w-12 h-12 rounded-full object-cover shrink-0"
                      />
                    ) : (
                      <span className="w-12 h-12 rounded-full bg-primary-tint flex items-center justify-center shrink-0">
                        <Mic size={20} className="text-primary" />
                      </span>
                    );
                  })()}
                  <div className="flex-1 min-w-0">
                    <div className="font-bold text-[15px] flex items-center gap-2">
                      {voiceNickname(v.name)}
                      {sel && (
                        <span className="text-[11px] text-primary bg-primary-tint rounded-full px-2.5 py-0.5 font-bold">
                          默认
                        </span>
                      )}
                    </div>
                    <div className="text-ink-mute text-[13px] mt-1 truncate">
                      {v.note}
                      {v.needs_azure_key ? (
                        <span className="ml-1.5 text-amber-600">· 需配置 Azure 口令</span>
                      ) : (
                        !v.has_sample && (
                          <span className="ml-1.5 text-amber-600">· 需联网生成，首次较慢</span>
                        )
                      )}
                    </div>
                  </div>
                  {sel && (
                    <Check size={18} strokeWidth={3} className="text-primary shrink-0" />
                  )}
                </button>
                <button
                  onClick={() => toggle(v.id, fetchPreviewUrl)}
                  className={cn(
                    "w-10 h-10 rounded-full flex items-center justify-center shrink-0 transition-all",
                    playing
                      ? "bg-primary text-white animate-pulse"
                      : "border-[1.5px] border-line hover:border-primary/50",
                  )}
                  title="试听"
                >
                  {loading ? (
                    <Loader2 size={16} className="animate-spin text-primary" />
                  ) : playing ? (
                    <Pause size={16} />
                  ) : (
                    <Play size={16} className="text-primary" />
                  )}
                </button>
                {failed && (
                  <span className="absolute -bottom-1 left-5 text-[11px] text-red-500 bg-white px-2 rounded-full shadow">
                    {errorMsg || "试听失败，检查网络后重试"}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      )}
      <div className="hint">
        点卡片即设为默认，再点一次取消。试听先找缓存样本，没有就现场合成。做视频第③步里也能单独换。
      </div>
    </div>
  );
}
