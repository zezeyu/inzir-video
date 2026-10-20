import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Bot, Check, Copy } from "lucide-react";
import { Card, CardBody } from "./ui/card";
import { Button } from "./ui/button";
import { get } from "../lib/api";
import { useI18n } from "../lib/i18n";

/** 智能体接入：一键复制话术（含 Key），粘贴给智能体即用。 */
export function AgentApiCard() {
  const { lang } = useI18n();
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
    onError: () => alert(lang === "zh" ? "复制失败，请重试" : "Could not copy. Try again."),
  });

  return (
    <Card>
      <CardBody>
        <div className="flex items-center gap-2 text-[15px] font-extrabold mb-1">
          <Bot size={18} className="text-primary" />
          {lang === "zh" ? "智能体 API" : "Assistant access"}
        </div>
        <div className="text-[13px] text-ink-mute mb-4">
          {lang === "zh" ? "复制接入说明，粘贴给你的智能体，就能让它帮你制作视频和数字人。" : "Copy the setup guide and give it to your assistant to make videos and digital humans."}
        </div>
        <Button onClick={() => copyM.mutate()} disabled={copyM.isPending}>
          {copied ? <Check size={16} /> : <Copy size={16} />}
          {lang === "zh"
            ? (copyM.isPending ? "生成中…" : copied ? "已复制，去粘贴给智能体吧" : "复制智能体接入话术")
            : (copyM.isPending ? "Preparing…" : copied ? "Copied. Paste it to your assistant." : "Copy assistant setup guide")}
        </Button>
      </CardBody>
    </Card>
  );
}
