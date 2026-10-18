import { useState } from "react";
import { Loader2, Music, Send } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { post } from "../lib/api";

type BgmMode = "none" | "smart" | "manual";

interface Props {
  videoPath: string;
  videoTitle: string;
  onClose: () => void;
  onPublished: () => void;
}

/** BGM 确认框：一键发送时若视频无 BGM，选配乐方式后再发布。 */
export function BgmDialog({ videoPath, videoTitle, onClose, onPublished }: Props) {
  const [mode, setMode] = useState<BgmMode>("smart");
  const [manualBgm, setManualBgm] = useState("");
  const [volume, setVolume] = useState(45);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState("");

  const canPublish = mode !== "manual" || manualBgm.trim().length > 0;

  const handlePublish = async () => {
    setPublishing(true);
    setError("");
    try {
      // 目前只有抖音开放了背景音乐 API，默认发抖音
      await post("/api/publish/publish", {
        platform: "douyin",
        video_path: videoPath,
        title: videoTitle,
        description: "",
        tags: [],
        bgm_mode: mode,
        bgm_name: mode === "manual" ? manualBgm.trim() : "",
        bgm_volume: volume / 100,
      });
      onPublished();
      onClose();
    } catch (e: any) {
      setError(e?.response?.data?.message || e.message || "发布失败");
    } finally {
      setPublishing(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[60] bg-ink/45 flex items-center justify-center p-6"
      onClick={onClose}
    >
      <div
        className="card w-full max-w-[480px] p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 text-lg font-extrabold mb-1">
          <Music size={20} className="text-primary" />
          配背景音乐
        </div>
        <div className="text-[13px] text-ink-mute mb-4">
          这个视频好像没有背景音乐，选一种方式再发布。
        </div>

        <div className="space-y-2.5">
          {(
            [
              ["none", "无需 BGM，直接发布", "就用现在的视频发布"],
              ["smart", "智能匹配抖音热门 BGM", "按视频内容自动配一首热门配乐"],
              ["manual", "手动输入想要的 BGM", "输入抖音上的音乐名，发布时自动搜索添加"],
            ] as [BgmMode, string, string][]
          ).map(([m, title, desc]) => (
            <label
              key={m}
              className={
                "flex items-start gap-3 p-3.5 rounded-2xl border-[1.5px] cursor-pointer transition-colors " +
                (mode === m
                  ? "border-primary bg-primary-tint/40"
                  : "border-line hover:border-primary/40")
              }
            >
              <input
                type="radio"
                name="bgm-mode"
                checked={mode === m}
                onChange={() => setMode(m)}
                className="mt-1 accent-primary"
              />
              <div>
                <div className="text-sm font-bold">{title}</div>
                <div className="text-xs text-ink-mute mt-0.5">{desc}</div>
                {m === "manual" && mode === "manual" && (
                  <Input
                    value={manualBgm}
                    onChange={(e) => setManualBgm(e.target.value)}
                    placeholder="输入抖音音乐名，如：热门卡点"
                    className="mt-2"
                    onClick={(e) => e.stopPropagation()}
                  />
                )}
              </div>
            </label>
          ))}
        </div>

        {mode !== "none" && (
          <div className="mt-4">
            <div className="flex items-center justify-between text-sm mb-1.5">
              <span className="font-bold">BGM 音量</span>
              <span className="text-ink-mute">{volume}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={100}
              value={volume}
              onChange={(e) => setVolume(Number(e.target.value))}
              className="w-full accent-primary"
            />
          </div>
        )}

        <div className="mt-3 text-xs text-ink-mute bg-canvas rounded-xl px-3 py-2">
          目前只有抖音开放了背景音乐 API，其他平台发布时不带 BGM。
        </div>

        {error && <div className="text-red-500 text-xs mt-2">{error}</div>}

        <div className="flex gap-2 justify-end mt-5">
          <Button variant="outline" onClick={onClose} disabled={publishing}>
            取消
          </Button>
          <Button onClick={handlePublish} disabled={!canPublish || publishing}>
            {publishing ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <Send size={16} />
            )}
            {publishing ? "发布中…" : "发布"}
          </Button>
        </div>
      </div>
    </div>
  );
}
