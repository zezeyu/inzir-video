import { Download, Loader2, Play, Plus, Share2, Undo2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { Button } from "../components/ui/button";
import { Card, CardBody } from "../components/ui/card";
import { PublishDialog } from "../components/PublishDialog";
import { get, mediaUrl, type TaskView } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { useWizard } from "../lib/wizard";

/**
 * 结果区：播放 / 下载 / 发出去 / 换文案重做 / 再做一条。
 */
export function Result() {
  const { t } = useI18n();
  const { taskId } = useParams();
  const nav = useNavigate();
  const reset = useWizard((s) => s.reset);
  const setWizard = useWizard((s) => s.set);
  const [view, setView] = useState<TaskView | null>(null);
  const [loading, setLoading] = useState(true);
  const [showPublish, setShowPublish] = useState(false);
  const [versionIdx, setVersionIdx] = useState(0);

  useEffect(() => {
    if (!taskId) return;
    let active = true;
    setLoading(true);
    setView(null);
    get<TaskView>(`/api/tasks/${taskId}`)
      .then((v) => {
        if (!active) return;
        if (v.status !== "done") {
          nav(`/progress/${taskId}`, { replace: true });
          return;
        }
        setView(v);
      })
      .catch(() => { if (active) setView(null); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [taskId, nav]);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh] gap-2 text-ink-mute text-sm">
        <Loader2 className="animate-spin" size={16} />
        正在加载…
      </div>
    );
  }
  if (!view) {
    return (
      <div className="card p-10 text-center text-ink-mute text-sm">
        找不到这条视频
      </div>
    );
  }

  // 多版本预览：video_urls 有多个时给切换 tab
  const allUrls = (view.video_urls?.length ? view.video_urls : (view.video_url ? [view.video_url] : []))
    .map((u) => mediaUrl(u));
  const currentUrl = allUrls[Math.min(versionIdx, allUrls.length - 1)] || null;
  const again = () => {
    reset();
    nav("/create");
  };

  return (
    <div>
      <PageHeader title={currentUrl ? "做好了" : t("result.mediaUnavailable")} sub={view.subject || view.title} backTo="/" />

      <div className="grid grid-cols-5 gap-6 mt-5">
        {/* 播放区 */}
        <div className="col-span-3">
          {/* 多版本切换 */}
          {allUrls.length > 1 && (
            <div className="flex gap-2 mb-3">
              {allUrls.map((_, i) => (
                <button
                  key={i}
                  onClick={() => setVersionIdx(i)}
                  className={
                    "px-4 py-1.5 rounded-full text-sm border transition-colors " +
                    (versionIdx === i
                      ? "bg-primary border-primary text-white font-bold"
                      : "border-line text-ink-soft hover:border-primary/40")
                  }
                >
                  版本 {i + 1}
                </button>
              ))}
            </div>
          )}
          <Card className="overflow-hidden">
            {currentUrl ? (
              <video
                key={currentUrl}
                src={currentUrl}
                controls
                className="w-full aspect-video bg-black"
              />
            ) : (
              <div className="aspect-video bg-canvas flex flex-col items-center justify-center gap-3 text-ink-mute">
                <Play size={36} />
                <span className="text-sm">{t("result.mediaUnavailableHint")}</span>
              </div>
            )}
          </Card>
          <div className="flex gap-3 mt-4 flex-wrap">
            {currentUrl && (
              <a href={currentUrl} download>
                <Button>
                  <Download size={16} />
                  保存到电脑
                </Button>
              </a>
            )}
            {/* 发出去：S6 已开放 */}
            <Button variant="outline" onClick={() => setShowPublish(true)} disabled={!currentUrl}>
              <Share2 size={16} />
              发出去
            </Button>
          </div>
        </div>

        {showPublish && view && (
          <PublishDialog
            videoPath={view.video_files?.[Math.min(versionIdx, view.video_files.length - 1)] || view.video_url || ""}
            videoTitle={view.title || "未命名视频"}
            onClose={() => setShowPublish(false)}
          />
        )}

        {/* 文案 + 操作 */}
        <div className="col-span-2 space-y-4">
          <Card>
            <CardBody>
              <div className="text-sm font-bold mb-2">这条的文案</div>
              <div className="text-[13.5px] text-ink-soft leading-relaxed whitespace-pre-wrap line-clamp-6">
                {view.script || "—"}
              </div>
            </CardBody>
          </Card>
          <Card>
            <CardBody className="space-y-2.5">
              <Button
                variant="outline"
                className="w-full justify-start"
                onClick={() => {
                  reset();
                  setWizard({ subject: view.subject || view.title || "", script: view.script || "", step: 2 });
                  nav("/create");
                }}
              >
                <Undo2 size={16} />
                文案可编辑，重做一条
              </Button>
              <div className="text-xs text-ink-mute px-1">
                不喜欢这版？微调文案或换画面，再做一次。
              </div>
              <Button className="w-full justify-start" onClick={again}>
                <Plus size={16} />
                再做一条
              </Button>
            </CardBody>
          </Card>
        </div>
      </div>
    </div>
  );
}
