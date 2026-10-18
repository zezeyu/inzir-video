import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Bot, Check, Copy } from "lucide-react";
import { Card, CardBody } from "./ui/card";
import { Button } from "./ui/button";
import { get } from "../lib/api";

/** 智能体接入：一键复制话术（含 Key），粘贴给智能体即用。 */
export function AgentApiCard() {
  const [copied, setCopied] = useState(false);

  const copyM = useMutation({
    mutationFn: async () => {
      const r = await get<{ skill: string }>("/api/agent/skill");
      await navigator.clipboard.writeText(r.skill);
      return r.skill;
    },
    onSuccess: () => {
      setCopied(true);
      setTimeout(() => setCopied(false), 3000);
    },
    onError: () => alert("复制失败，请重试"),
  });

  return (
    <Card>
      <CardBody>
        <div className="flex items-center gap-2 text-[15px] font-extrabold mb-1">
          <Bot size={18} className="text-primary" />
          智能体 API
        </div>
        <div className="text-[13px] text-ink-mute mb-4">
          点一下按钮，复制智能体调用话术（含 inzir 命令行用法）。粘贴给你的 AI 智能体，它就能调本软件剪视频、做数字人。
        </div>
        <Button onClick={() => copyM.mutate()} disabled={copyM.isPending}>
          {copied ? <Check size={16} /> : <Copy size={16} />}
          {copyM.isPending ? "生成中…" : copied ? "已复制，去粘贴给智能体吧" : "复制智能体接入话术"}
        </Button>
      </CardBody>
    </Card>
  );
}
