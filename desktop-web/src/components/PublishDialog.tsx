import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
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
  const nav = useNavigate();
  const [selected, setSelected] = useState<string[]>([]);
  const [scheduleTime, setScheduleTime] = useState("");
  // S6b：逐平台状态 idle | publishing | success | failed
  const [status, setStatus] = useState<Record<string, "publishing" | "success" | "failed">>({});
  const [messages, setMessages] = useState<Record<string, string>>({});
  const [workUrls, setWorkUrls] = useState<Record<string, string>>({});
  // S6b：失败分类（login_expired | platform_rejected | network | unknown），network 可重试
  const [errorCat, setErrorCat] = useState<Record<string, string>>({});

  const { data: accounts } = useQuery({
    queryKey: ["publish-accounts"],
    queryFn: async () => {
      const res: any = await get("/api/publish/accounts");
      return (res.data as PublishAccount[]).filter((a) => a.connected);
    },
  });

  const { data: scheduledData, refetch: refetchScheduled } = useQuery({
    queryKey: ["publish-scheduled"],
    queryFn: async () => {
      const res: any = await get("/api/publish/scheduled");
      return res.data as any[];
    },
  });

  const publishOne = async (platform: string) => {
    setStatus((s) => ({ ...s, [platform]: "publishing" }));
    // 定时发布→后端入队，前端提示
    if (scheduleTime) {
      setMessages((m) => ({ ...m, [platform]: "定时中…" }));
    } else {
      setMessages((m) => ({ ...m, [platform]: "发布中…" }));
    }
    try {
      const res: any = await post("/api/publish/publish", {
        platform,
        video_path: videoPath,
        title: videoTitle,
        description: "",
        tags: [],
        schedule_time: scheduleTime || null,
      });
      if (scheduleTime) {
        setStatus((s) => ({ ...s, [platform]: "success" }));
        setMessages((m) => ({ ...m, [platform]: res.message || "已定时" }));
        refetchScheduled();
      } else {
        setStatus((s) => ({ ...s, [platform]: "success" }));
        setMessages((m) => ({ ...m, [platform]: "发布成功 ✓" }));
        const url = res?.data?.work_url;
        if (url) setWorkUrls((w) => ({ ...w, [platform]: url }));
      }
    } catch (e: any) {
      setStatus((s) => ({ ...s, [platform]: "failed" }));
      // 后端返回 {message, category} 说人话
      const detail = e?.response?.data?.detail;
      const msg = typeof detail === "object" ? detail.message : (e?.response?.data?.message || e.message || "发布失败");
      const cat = typeof detail === "object" ? detail.category : "unknown";
      setMessages((m) => ({ ...m, [platform]: msg }));
      setErrorCat((c) => ({ ...c, [platform]: cat }));
    }
  };

  const cancelScheduled = async (id: string) => {
    try {
      await (await import("../lib/api")).del(`/api/publish/scheduled/${id}`);
      refetchScheduled();
    } catch (e: any) {
      alert(e?.response?.data?.message || "取消失败");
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
            还没连接发布账号，去{" "}
            <button onClick={() => { onClose(); nav("/settings"); }} className="text-blue-600 underline">
              设置页
            </button>{" "}
            连接。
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
                      {/* S6b：网络失败给重试按钮 */}
                      {status[acc.platform] === "failed" && errorCat[acc.platform] === "network" && (
                        <button
                          onClick={() => publishOne(acc.platform)}
                          className="text-blue-600 ml-2 underline"
                        >
                          重试
                        </button>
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

            {/* S6c：定时队列 */}
            {scheduledData && scheduledData.length > 0 && (
              <div className="mt-4 pt-4 border-t">
                <h4 className="text-sm font-semibold mb-2">定时队列</h4>
                <div className="space-y-2">
                  {scheduledData.map((t: any) => (
                    <div key={t.id} className="text-sm p-2 border rounded flex items-center gap-2">
                      <span>{t.title?.slice(0, 12)}</span>
                      <span className="text-gray-500">{t.platform}</span>
                      <span className="text-gray-500">{t.schedule_time?.slice(5, 16)}</span>
                      <span className={
                        t.status === "done" ? "text-green-600"
                        : t.status === "failed" ? "text-red-600"
                        : t.status === "publishing" ? "text-blue-600"
                        : "text-gray-500"
                      }>
                        {t.status === "waiting" ? "等待中" : t.status === "publishing" ? "发布中" : t.status === "done" ? "已发布 ✓" : `失败：${t.result}`}
                      </span>
                      {t.work_url && (
                        <a href={t.work_url} target="_blank" rel="noreferrer" className="text-blue-600 underline">查看</a>
                      )}
                      {t.status === "waiting" && (
                        <button
                          onClick={() => cancelScheduled(t.id)}
                          className="text-red-500 ml-auto text-xs"
                        >
                          取消
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
