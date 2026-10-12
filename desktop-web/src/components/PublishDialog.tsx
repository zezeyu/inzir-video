import { useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { Loader2, Send, CheckCircle2 } from "lucide-react";
import { Button } from "./ui/button";
import { get, post } from "../lib/api";

interface PublishAccount {
  platform: string;
  name: string;
  connected: boolean;
}

interface Props {
  videoPath: string;
  videoTitle: string;
  onClose: () => void;
}

export function PublishDialog({ videoPath, videoTitle, onClose }: Props) {
  const [selected, setSelected] = useState<string[]>([]);
  const [scheduleTime, setScheduleTime] = useState("");
  const [results, setResults] = useState<Record<string, string>>({});

  const { data: accounts } = useQuery({
    queryKey: ["publish-accounts"],
    queryFn: async () => {
      const res = await get("/api/publish/accounts");
      return (res.data as PublishAccount[]).filter((a) => a.connected);
    },
  });

  const publishMutation = useMutation({
    mutationFn: async (platform: string) => {
      const res = await post("/api/publish/publish", {
        platform,
        video_path: videoPath,
        title: videoTitle,
        description: "",
        tags: [],
        schedule_time: scheduleTime || null,
      });
      return { platform, ok: true };
    },
    onSuccess: ({ platform }) => {
      setResults((r) => ({ ...r, [platform]: "发布成功 ✓" }));
    },
    onError: (e: any, platform) => {
      setResults((r) => ({ ...r, [platform]: `失败：${e.message}` }));
    },
  });

  const toggle = (p: string) => {
    setSelected((s) => (s.includes(p) ? s.filter((x) => x !== p) : [...s, p]));
  };

  const handlePublish = () => {
    selected.forEach((p) => publishMutation.mutate(p));
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg p-6 w-96 max-h-[80vh] overflow-y-auto">
        <h3 className="text-lg font-semibold mb-4">发出去</h3>

        {!accounts?.length ? (
          <p className="text-sm text-gray-500">
            还没连接发布账号，去 <a href="/settings" className="text-blue-600">设置页</a> 连接。
          </p>
        ) : (
          <>
            <div className="space-y-2 mb-4">
              {accounts.map((acc) => (
                <label key={acc.platform} className="flex items-center gap-2 p-2 border rounded cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selected.includes(acc.platform)}
                    onChange={() => toggle(acc.platform)}
                  />
                  <span>{acc.name}</span>
                  {results[acc.platform] && (
                    <span className="text-sm text-green-600 ml-auto">{results[acc.platform]}</span>
                  )}
                </label>
              ))}
            </div>

            <div className="mb-4">
              <label className="text-sm text-gray-600">定时发布（可选）</label>
              <input
                type="datetime-local"
                value={scheduleTime}
                onChange={(e) => setScheduleTime(e.target.value)}
                className="w-full mt-1 p-2 border rounded"
              />
            </div>

            <div className="flex gap-2 justify-end">
              <Button variant="outline" onClick={onClose}>取消</Button>
              <Button
                onClick={handlePublish}
                disabled={!selected.length || publishMutation.isPending}
                className="flex items-center gap-1"
              >
                {publishMutation.isPending ? <Loader2 className="animate-spin" size={16} /> : <Send size={16} />}
                {scheduleTime ? "定时发布" : "立即发布"}
              </Button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
