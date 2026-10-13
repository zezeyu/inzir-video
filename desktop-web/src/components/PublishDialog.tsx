import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Loader2, Send } from "lucide-react";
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
  // S6b：逐平台状态 idle | publishing | success | failed
  const [status, setStatus] = useState<Record<string, "publishing" | "success" | "failed">>({});
  const [messages, setMessages] = useState<Record<string, string>>({});
  const [workUrls, setWorkUrls] = useState<Record<string, string>>({});

  const { data: accounts } = useQuery({
    queryKey: ["publish-accounts"],
    queryFn: async () => {
      const res: any = await get("/api/publish/accounts");
      return (res.data as PublishAccount[]).filter((a) => a.connected);
    },
  });

  const publishOne = async (platform: string) => {
    setStatus((s) => ({ ...s, [platform]: "publishing" }));
    setMessages((m) => ({ ...m, [platform]: "发布中…" }));
    try {
      const res: any = await post("/api/publish/publish", {
        platform,
        video_path: videoPath,
        title: videoTitle,
        description: "",
        tags: [],
        schedule_time: scheduleTime || null,
      });
      setStatus((s) => ({ ...s, [platform]: "success" }));
      setMessages((m) => ({ ...m, [platform]: "发布成功 ✓" }));
      const url = res?.data?.work_url;
      if (url) setWorkUrls((w) => ({ ...w, [platform]: url }));
    } catch (e: any) {
      setStatus((s) => ({ ...s, [platform]: "failed" }));
      // 后端已说人话，直接展示
      const msg = e?.response?.data?.message || e.message || "发布失败";
      setMessages((m) => ({ ...m, [platform]: msg }));
    }
  };

  const toggle = (p: string) => {
    setSelected((s) => (s.includes(p) ? s.filter((x) => x !== p) : [...s, p]));
  };

  const publishing = Object.values(status).some((v) => v === "publishing");

  const handlePublish = () => {
    selected.forEach((p) => publishOne(p));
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
                <div key={acc.platform} className="p-2 border rounded">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selected.includes(acc.platform)}
                      onChange={() => toggle(acc.platform)}
                      disabled={status[acc.platform] === "publishing"}
                    />
                    <span>{acc.name}</span>
                    {status[acc.platform] === "publishing" && (
                      <Loader2 size={14} className="animate-spin ml-auto" />
                    )}
                  </label>
                  {messages[acc.platform] && (
                    <div className="text-sm mt-1 ml-6">
                      <span className={
                        status[acc.platform] === "success" ? "text-green-600"
                        : status[acc.platform] === "failed" ? "text-red-600"
                        : "text-gray-500"
                      }>
                        {messages[acc.platform]}
                      </span>
                      {workUrls[acc.platform] && (
                        <a
                          href={workUrls[acc.platform]}
                          target="_blank"
                          rel="noreferrer"
                          className="text-blue-600 ml-2 underline"
                        >
                          查看作品
                        </a>
                      )}
                    </div>
                  )}
                </div>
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
                disabled={!selected.length || publishing}
                className="flex items-center gap-1"
              >
                {publishing ? <Loader2 className="animate-spin" size={16} /> : <Send size={16} />}
                {scheduleTime ? "定时发布" : "立即发布"}
              </Button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
