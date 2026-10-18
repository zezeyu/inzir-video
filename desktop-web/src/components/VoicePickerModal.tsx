import { useState } from "react";
import { Check, Loader2, Mic, Play, Square, X } from "lucide-react";
import { API_BASE, post } from "../lib/api";
import { voiceAvatar, voiceNickname } from "../lib/voiceMeta";
import { cn } from "../lib/utils";

export interface VoiceOption {
  id: string;
  name: string;
  note: string;
  has_sample: boolean;
  needs_azure_key: boolean;
}

interface Props {
  voices: VoiceOption[];
  selectedId: string;
  onSelect: (id: string) => void;
  onClose: () => void;
}

/** 音色选择弹窗：不出向导，全量音色+试听，取消/确定 */
export default function VoicePickerModal({ voices, selectedId, onSelect, onClose }: Props) {
  const [draft, setDraft] = useState(selectedId);
  const [playing, setPlaying] = useState<string | null>(null);
  const [loading, setLoading] = useState<string | null>(null);
  const [audio, setAudio] = useState<HTMLAudioElement | null>(null);

  const stop = () => {
    audio?.pause();
    setAudio(null);
    setPlaying(null);
  };

  const toggle = async (id: string) => {
    if (playing === id) {
      stop();
      return;
    }
    stop();
    setLoading(id);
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
        setPlaying(null);
        if (audioUrl.startsWith("blob:")) URL.revokeObjectURL(audioUrl);
      };
      setAudio(a);
      setPlaying(id);
      await a.play();
    } catch (e) {
      alert(e instanceof Error ? e.message : "试听失败");
    } finally {
      setLoading(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-3xl w-full max-w-2xl max-h-[80vh] flex flex-col shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-6 py-4 border-b border-line">
          <div className="font-extrabold text-lg">选个声音</div>
          <button onClick={onClose} className="p-1.5 hover:bg-canvas rounded-full">
            <X size={20} className="text-ink-mute" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-6 py-4 grid grid-cols-2 gap-3">
          {voices.map((v) => {
            const sel = draft === v.id;
            const av = voiceAvatar(v.id);
            return (
              <div
                key={v.id}
                onClick={() => setDraft(sel ? "" : v.id)}
                className={cn(
                  "rounded-2xl border-[1.5px] p-3.5 flex items-center gap-3 cursor-pointer transition-all",
                  sel
                    ? "border-primary bg-primary-tint/50 shadow-primary"
                    : "border-line bg-white hover:border-primary/40",
                )}
              >
                {av ? (
                  <img src={av} alt="" className="w-10 h-10 rounded-full object-cover shrink-0" />
                ) : (
                  <span className="w-10 h-10 rounded-full bg-primary-tint flex items-center justify-center shrink-0">
                    <Mic size={18} className="text-primary" />
                  </span>
                )}
                <div className="flex-1 min-w-0">
                  <div className="font-bold text-sm truncate">{voiceNickname(v.name)}</div>
                  <div className="text-ink-mute text-xs truncate">
                    {v.note}
                    {v.needs_azure_key && <span className="text-amber-600"> · 需配置口令</span>}
                    {!v.has_sample && !v.needs_azure_key && (
                      <span className="text-amber-600"> · 需联网生成</span>
                    )}
                  </div>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    toggle(v.id);
                  }}
                  disabled={loading === v.id}
                  className="w-8 h-8 rounded-full bg-primary-tint flex items-center justify-center shrink-0 hover:bg-primary/20"
                  title="试听"
                >
                  {loading === v.id ? (
                    <Loader2 size={15} className="animate-spin text-primary" />
                  ) : playing === v.id ? (
                    <Square size={14} className="text-primary" />
                  ) : (
                    <Play size={14} className="text-primary ml-0.5" />
                  )}
                </button>
                {sel && <Check size={16} strokeWidth={3} className="text-primary shrink-0" />}
              </div>
            );
          })}
        </div>
        <div className="flex gap-3 px-6 py-4 border-t border-line">
          <button
            onClick={onClose}
            className="flex-1 py-2.5 rounded-xl border-[1.5px] border-line font-bold text-ink hover:bg-canvas"
          >
            取消
          </button>
          <button
            onClick={() => {
              stop();
              onSelect(draft);
              onClose();
            }}
            className="flex-1 py-2.5 rounded-xl bg-primary text-white font-bold hover:bg-primary-dark"
          >
            确定
          </button>
        </div>
      </div>
    </div>
  );
}
