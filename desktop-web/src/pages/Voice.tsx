import { useQuery } from "@tanstack/react-query";
import { Check, Loader2 } from "lucide-react";
import { useState } from "react";
import { PageHeader } from "../components/PageHeader";
import { Card, CardBody } from "../components/ui/card";
import { get } from "../lib/api";
import { voiceAvatar, voiceNickname } from "../lib/voiceMeta";
import { cn } from "../lib/utils";

interface Voice {
  id: string;
  name: string;
  note: string;
  is_v2: boolean;
}

const DEFAULT_VOICE_KEY = "inzir.defaultVoice";

/**
 * 音色页：选一个默认声音，做视频时自动用它（存在本机）。
 * 试听需要配音服务，暂未开放。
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
            return (
              <button
                key={v.id}
                onClick={() => choose(v.id)}
                className={cn(
                  "card p-5 flex items-center gap-4 text-left transition-all hover:-translate-y-0.5",
                  sel
                    ? "ring-2 ring-primary ring-offset-2 ring-offset-canvas"
                    : "border-[1.5px] border-transparent hover:border-primary/30",
                )}
              >
                <img
                  src={voiceAvatar(v.id)}
                  alt=""
                  className="w-12 h-12 rounded-full object-cover shrink-0"
                />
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
                  </div>
                </div>
                {sel && (
                  <Check size={18} strokeWidth={3} className="text-primary shrink-0" />
                )}
              </button>
            );
          })}
        </div>
      )}
      <div className="hint">
        点卡片即设为默认，再点一次取消。做视频第③步里也能单独换。
      </div>
    </div>
  );
}
