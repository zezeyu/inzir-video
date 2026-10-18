import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Bot, Copy, KeyRound } from "lucide-react";
import { Card, CardBody } from "./ui/card";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { get, post } from "../lib/api";

/** 智能体 API：生成 Key，智能体凭 Key 调 /api/agent/* */
export function AgentApiCard() {
  const qc = useQueryClient();
  const [showKey, setShowKey] = useState(false);
  const [newKey, setNewKey] = useState("");

  const { data } = useQuery({
    queryKey: ["agent-api-key"],
    queryFn: () => get<{ has_key: boolean; masked: string }>("/api/agent/key"),
  });

  const genM = useMutation({
    mutationFn: () => post<{ key: string }>("/api/agent/key/generate", {}),
    onSuccess: (r) => {
      setNewKey(r.key);
      setShowKey(true);
      qc.invalidateQueries({ queryKey: ["agent-api-key"] });
    },
  });

  const revokeM = useMutation({
    mutationFn: () => post("/api/agent/key/revoke", {}),
    onSuccess: () => {
      setNewKey("");
      setShowKey(false);
      qc.invalidateQueries({ queryKey: ["agent-api-key"] });
    },
  });

  return (
    <Card>
      <CardBody>
        <div className="flex items-center gap-2 text-[15px] font-extrabold mb-1">
          <Bot size={18} className="text-primary" />
          智能体 API
        </div>
        <div className="text-[13px] text-ink-mute mb-4">
          给外部 AI 智能体用的接口：凭 Key 调用剪视频、做数字人、查作品。接口文档见{" "}
          <span className="font-mono text-xs bg-canvas px-1.5 py-0.5 rounded">/api/docs</span>
        </div>

        {newKey && showKey ? (
          <div className="mb-3">
            <div className="text-xs text-ink-mute mb-1">新 Key（只显示一次，请复制保存）：</div>
            <div className="flex gap-2">
              <Input value={newKey} readOnly className="font-mono text-xs flex-1" />
              <Button
                size="sm"
                variant="outline"
                onClick={() => navigator.clipboard.writeText(newKey)}
              >
                <Copy size={14} />
                复制
              </Button>
            </div>
          </div>
        ) : data?.has_key ? (
          <div className="text-sm mb-3">
            <span className="text-ink-mute">当前 Key：</span>
            <span className="font-mono text-xs bg-canvas px-2 py-1 rounded">{data.masked}</span>
          </div>
        ) : (
          <div className="text-sm text-ink-mute mb-3">未启用</div>
        )}

        <div className="flex gap-2">
          <Button
            size="sm"
            onClick={() => genM.mutate()}
            disabled={genM.isPending}
          >
            <KeyRound size={14} />
            {data?.has_key ? "重新生成" : "生成 Key"}
          </Button>
          {data?.has_key && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => revokeM.mutate()}
              disabled={revokeM.isPending}
              className="!text-red-600 !border-red-200"
            >
              停用
            </Button>
          )}
          <a
            href="/api/docs"
            target="_blank"
            rel="noreferrer"
            className="text-xs text-primary underline self-center ml-1"
          >
            接口文档
          </a>
        </div>
        <div className="text-xs text-ink-mute mt-3">
          智能体调用示例：<span className="font-mono">curl -H "X-Agent-Key: 你的Key" http://127.0.0.1:8765/api/agent/capabilities</span>
        </div>
      </CardBody>
    </Card>
  );
}
