import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Loader2, Link2, Unlink } from "lucide-react";
import { Card, CardBody } from "./ui/card";
import { Button } from "./ui/button";
import { get, post, del } from "../lib/api";
import { cn } from "../lib/utils";

interface PublishAccount {
  platform: string;
  name: string;
  connected: boolean;
  connected_at?: string;
  nickname?: string;
}

const PLATFORM_URLS: Record<string, string> = {
  douyin: "https://creator.douyin.com/",
  kuaishou: "https://cp.kuaishou.com/",
  xiaohongshu: "https://creator.xiaohongshu.com/",
  bilibili: "https://member.bilibili.com/",
  tencent: "https://channels.weixin.qq.com/",
};

export function PublishAccounts() {
  const queryClient = useQueryClient();
  const [connecting, setConnecting] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["publish-accounts"],
    queryFn: async () => {
      const res: any = await get("/api/publish/accounts");
      return res.data as PublishAccount[];
    },
  });

  const connectMutation = useMutation({
    mutationFn: async (platform: string) => {
      // Electron 弹窗打开登录页，用户扫码
      const url = PLATFORM_URLS[platform];
      if ((window as any).electronAPI?.openPublishLogin) {
        await (window as any).electronAPI.openPublishLogin(url, platform);
      } else {
        // 降级：新窗口打开
        window.open(url, "_blank", "width=800,height=600");
      }
      // 假设用户已扫码，标记连接（实际应由 Electron 回调确认）
      return post(`/api/publish/accounts/${platform}/connect`, { nickname: "" });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["publish-accounts"] });
      setConnecting(null);
    },
    onError: () => setConnecting(null),
  });

  const disconnectMutation = useMutation({
    mutationFn: (platform: string) => del(`/api/publish/accounts/${platform}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["publish-accounts"] }),
  });

  if (isLoading) {
    return <Card><CardBody className="flex items-center gap-2"><Loader2 className="animate-spin" /> 加载中…</CardBody></Card>;
  }

  return (
    <Card>
      <CardBody>
        <h3 className="text-lg font-semibold mb-4">发布账号</h3>
        <p className="text-sm text-gray-500 mb-4">连接后可在结果页一键发布到各平台</p>
        <div className="space-y-3">
          {(data || []).map((acc) => (
            <div key={acc.platform} className="flex items-center justify-between p-3 border rounded-lg">
              <div className="flex items-center gap-3">
                <span className="font-medium">{acc.name}</span>
                {acc.connected && (
                  <span className="flex items-center gap-1 text-green-600 text-sm">
                    <CheckCircle2 size={16} /> 已连接 ✓
                    {acc.nickname && <span className="text-gray-500">({acc.nickname})</span>}
                  </span>
                )}
              </div>
              {acc.connected ? (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => disconnectMutation.mutate(acc.platform)}
                  className={cn("flex items-center gap-1")}
                >
                  <Unlink size={14} /> 断开
                </Button>
              ) : (
                <Button
                  size="sm"
                  disabled={connecting === acc.platform}
                  onClick={() => {
                    setConnecting(acc.platform);
                    connectMutation.mutate(acc.platform);
                  }}
                  className="flex items-center gap-1"
                >
                  {connecting === acc.platform ? (
                    <Loader2 size={14} className="animate-spin" />
                  ) : (
                    <Link2 size={14} />
                  )}
                  连接账号
                </Button>
              )}
            </div>
          ))}
        </div>
      </CardBody>
    </Card>
  );
}
