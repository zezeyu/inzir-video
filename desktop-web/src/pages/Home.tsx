import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Clapperboard, Flame, History } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { CoverCard } from "../components/CoverCard";
import { AgentApiCard } from "../components/AgentApiCard";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card } from "../components/ui/card";
import { get, mediaUrl, type PageData, type TaskView } from "../lib/api";
import { useI18n } from "../lib/i18n";

interface Work {
  id: string;
  title: string;
  updated_at: string;
  media_url?: string;
}

export function Home() {
  const { t } = useI18n();
  const nav = useNavigate();
  const tasksQ = useQuery({
    queryKey: ["tasks"],
    queryFn: () => get<PageData<TaskView>>("/api/tasks?page=1&page_size=5"),
  });
  const worksQ = useQuery({
    queryKey: ["works"],
    queryFn: () => get<Work[]>("/api/works"),
  });

  const making = tasksQ.data?.items.find((x) => x.status === "working");
  const works = (worksQ.data ?? []).slice(0, 3);
  const hour = new Date().getHours();
  const hello = hour < 6 ? "凌晨好" : hour < 12 ? "上午好" : hour < 18 ? "下午好" : "晚上好";

  return (
    <div>
      {/* 问候横幅 */}
      <div className="rounded-sheet p-10 text-white relative overflow-hidden bg-[linear-gradient(120deg,#2563EB_0%,#4F86F7_55%,#7BA7FA_100%)]">
        <div className="absolute -right-16 -top-20 w-72 h-72 rounded-full bg-white/10" />
        <div className="absolute right-16 -bottom-28 w-56 h-56 rounded-full bg-white/10" />
        <h1 className="text-3xl font-extrabold">
          {hello}，{t("home.greeting")}
        </h1>
        <p className="mt-3 text-[15px] opacity-90">{t("home.greetingSub")}</p>
        <div className="mt-6 flex gap-3">
          <Button variant="white" onClick={() => nav("/create")}>
            {t("home.startVideo")}
          </Button>
          <Button
            variant="white"
            className="!bg-white/15 !text-white border-[1.5px] border-white/60 hover:!bg-white/25"
            onClick={() => nav("/viral")}
          >
            {t("nav.viral")}
          </Button>
        </div>
      </div>

      {/* 快速开始 */}
      <div className="section-title">{t("home.quickStart")}</div>
      <div className="grid grid-cols-3 gap-4">
        <button
          className="card p-6 text-left transition-all hover:-translate-y-1 hover:shadow-lift border-[1.5px] border-transparent hover:border-primary/20"
          onClick={() => nav("/create")}
        >
          <div className="w-11 h-11 rounded-[13px] bg-primary-tint flex items-center justify-center">
            <Clapperboard className="text-primary" size={22} />
          </div>
          <h3 className="text-[16.5px] font-extrabold mt-3.5 mb-1.5">
            {t("home.newVideo")}
          </h3>
          <p className="text-ink-mute text-[13px] leading-relaxed">
            {t("home.newVideoDesc")}
          </p>
        </button>
        <button
          className="card p-6 text-left transition-all hover:-translate-y-1 hover:shadow-lift border-[1.5px] border-transparent hover:border-primary/20"
          onClick={() => nav("/viral")}
        >
          <div className="w-11 h-11 rounded-[13px] bg-red-50 flex items-center justify-center">
            <Flame className="text-rose-600" size={22} />
          </div>
          <h3 className="text-[16.5px] font-extrabold mt-3.5 mb-1.5">
            {t("nav.viral")}
          </h3>
          <p className="text-ink-mute text-[13px] leading-relaxed">
            挑条同行爆款，换成你的内容
          </p>
        </button>
        <button
          className="card p-6 text-left transition-all hover:-translate-y-1 hover:shadow-lift border-[1.5px] border-transparent hover:border-primary/20"
          onClick={() => nav("/works")}
        >
          <div className="w-11 h-11 rounded-[13px] bg-orange-50 flex items-center justify-center">
            <History className="text-orange-500" size={22} />
          </div>
          <h3 className="text-[16.5px] font-extrabold mt-3.5 mb-1.5">
            {t("home.howFar")}
          </h3>
          <p className="text-ink-mute text-[13px] leading-relaxed">
            {making ? "1 条视频正在制作中" : "暂无正在制作的视频"}
          </p>
        </button>
      </div>

      <div className="section-title">{t("home.agentAccess")}</div>
      <AgentApiCard />

      {/* 正在制作 */}
      {making && (
        <>
          <div className="section-title">{t("home.making")}</div>
          <Card className="p-5 flex items-center gap-5">
            <div className="w-[86px] h-[54px] rounded-[10px] bg-gradient-to-br from-[#6E8FD9] to-[#A9C0F0] shrink-0" />
            <div className="flex-1">
              <div className="font-bold text-[14.5px]">
                {making.subject || making.title || "视频制作中"}
              </div>
              <div className="h-2 rounded-full bg-canvas overflow-hidden my-2 max-w-[420px]">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-primary to-[#5B8DF6] transition-all"
                  style={{ width: `${making.progress}%` }}
                />
              </div>
              <div className="text-ink-mute text-xs">
                {making.stages.find((s) => s.state === "doing")?.name ??
                  "准备中"}{" "}
                · {making.progress}%
              </div>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => nav(`/progress/${making.task_id}`)}
            >
              {t("home.viewProgress")}
              <ArrowRight size={14} />
            </Button>
          </Card>
        </>
      )}

      {/* 最近的作品 */}
      <div className="section-title">{t("home.recentWorks")}</div>
      {works.length === 0 ? (
        <Card className="p-10 text-center text-ink-mute text-sm">
          {t("common.empty")}，去<Link to="/create" className="text-primary font-bold">做一条新视频</Link>吧
        </Card>
      ) : (
        <div className="grid grid-cols-3 gap-4">
          {works.map((w) => (
            <CoverCard
              key={w.id}
              title={w.title}
              sub={w.updated_at?.slice(0, 10)}
              cover={w.media_url ? mediaUrl(w.media_url) : undefined}
              coverKind="video"
              coverThumb={mediaUrl(`/media/thumb/workfile/${w.id}`)}
            />
          ))}
        </div>
      )}

      {making && (
        <div className="mt-6">
          <Badge variant="tint">制作中：{making.progress}%</Badge>
        </div>
      )}
    </div>
  );
}
