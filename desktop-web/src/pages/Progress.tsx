import { Check, Loader2, RotateCcw, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Button } from "../components/ui/button";
import { Card, CardBody } from "../components/ui/card";
import { get, subscribeTaskEvents, type TaskView } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { cn } from "../lib/utils";

/**
 * 全屏进度页：六阶段 + 百分比，SSE 驱动（兜底 1s 轮询）。
 * 做完后：成功 → 结果页，失败 → 人话提示 + 换个做法重来。
 */
export function Progress() {
  const { taskId } = useParams();
  const nav = useNavigate();
  const { t } = useI18n();
  const [view, setView] = useState<TaskView | null>(null);
  const [gone, setGone] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [retryNonce, setRetryNonce] = useState(0);

  useEffect(() => {
    if (!taskId) {
      setLoadError(true);
      return;
    }
    let active = true;
    get<TaskView>(`/api/tasks/${taskId}`)
      .then((v) => {
        if (!active) return;
        setLoadError(false);
        setView(v);
        if (v.status === "done") nav(`/result/${taskId}`, { replace: true });
      })
      .catch(() => { if (active) setLoadError(true); });
    const unsub = subscribeTaskEvents(
      taskId,
      (v) => {
        if (!active) return;
        setLoadError(false);
        setView(v);
        if (v.status === "done") nav(`/result/${taskId}`, { replace: true });
      },
      () => { if (active) setGone(true); },
    );
    return () => { active = false; unsub(); };
  }, [taskId, nav, retryNonce]);

  if (gone || (!view && loadError)) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <Card className="w-full max-w-[520px]">
          <CardBody className="p-8 text-center">
            <div className="text-lg font-extrabold">{t("progress.unavailableTitle")}</div>
            <p className="text-sm text-ink-mute mt-2">{t("progress.unavailableDetail")}</p>
            <div className="flex justify-center gap-3 mt-6">
              <Button onClick={() => { setView(null); setGone(false); setLoadError(false); setRetryNonce((n) => n + 1); }}>{t("progress.retry")}</Button>
              <Button variant="outline" onClick={() => nav("/")}>{t("progress.home")}</Button>
            </div>
          </CardBody>
        </Card>
      </div>
    );
  }

  if (!view) {
    return (
      <div className="flex items-center justify-center min-h-[60vh] gap-2 text-ink-mute text-sm">
        <Loader2 className="animate-spin" size={16} />
        正在连接制作任务…
      </div>
    );
  }

  const done = view.stages.filter((s) => s.state === "done").length;
  const total = view.stages.length;
  const failed = view.status === "failed";

  return (
    <div className="flex items-center justify-center min-h-[72vh]">
      <Card className="w-full max-w-[640px]">
        <CardBody className="p-9">
          <div className="text-center">
            <div className="text-[22px] font-extrabold">
              {failed ? "这次没做出来" : "正在为你剪辑视频"}
            </div>
            <div className="text-ink-mute text-sm mt-2">
              {failed
                ? "换个说法或画面再试一次，大部分情况都能成"
                : view.subject || view.title || "正在准备"}
            </div>
          </div>

          {!failed && (
            <>
              {/* 大百分比 */}
              <div className="text-center my-8">
                <div className="text-[56px] font-extrabold text-primary leading-none">
                  {view.progress}
                  <span className="text-2xl">%</span>
                </div>
              </div>

              {/* 六阶段 */}
              <div className="space-y-3">
                {view.stages.map((s) => (
                  <div key={s.key} className="flex items-center gap-3.5">
                    <span
                      className={cn(
                        "w-7 h-7 rounded-full flex items-center justify-center shrink-0",
                        s.state === "done" && "bg-primary text-white",
                        s.state === "doing" && "bg-primary-tint text-primary",
                        s.state === "todo" && "bg-canvas text-ink-mute",
                      )}
                    >
                      {s.state === "done" ? (
                        <Check size={15} strokeWidth={3} />
                      ) : s.state === "doing" ? (
                        <Loader2 size={15} className="animate-spin" />
                      ) : (
                        <span className="w-2 h-2 rounded-full bg-current opacity-40" />
                      )}
                    </span>
                    <span
                      className={cn(
                        "text-[14.5px]",
                        s.state === "doing"
                          ? "font-extrabold text-ink"
                          : "text-ink-soft",
                      )}
                    >
                      {s.name}
                    </span>
                    {s.state === "doing" && (
                      <span className="ml-auto text-xs text-primary font-bold">
                        进行中
                      </span>
                    )}
                  </div>
                ))}
              </div>

              {/* 进度条 */}
              <div className="h-2.5 rounded-full bg-canvas overflow-hidden mt-7">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-primary to-[#5B8DF6] transition-all duration-500"
                  style={{ width: `${view.progress}%` }}
                />
              </div>
              <div className="text-center text-ink-mute text-xs mt-2.5">
                已完成 {done} / {total} 个阶段
              </div>
            </>
          )}

          {failed && (
            <div className="mt-7 rounded-2xl bg-red-50 p-6 text-center">
              <XCircle className="text-red-500 mx-auto mb-3" size={36} />
              <div className="text-red-600 text-sm leading-relaxed">
                {view.error || "制作失败了"}
              </div>
            </div>
          )}

          <div className="flex justify-center gap-3 mt-8">
            {failed ? (
              <>
                <Button variant="outline" onClick={() => nav("/create")}>
                  <RotateCcw size={15} />
                  换个做法重来
                </Button>
                <Button variant="ghost" onClick={() => nav("/")}>
                  回首页
                </Button>
              </>
            ) : (
              <Button variant="outline" onClick={() => nav("/")}>
                先去忙别的，做好了提醒我
              </Button>
            )}
          </div>
          {gone && !failed && (
            <div className="text-center text-ink-mute text-xs mt-4">
              连接断开了，正在后台继续制作…
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
