import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Pencil, Play, RefreshCw, Send, Trash2, X } from "lucide-react";
import { useState } from "react";
import { PageHeader } from "../components/PageHeader";
import { MediaCover } from "../components/MediaCover";
import { BgmDialog } from "../components/BgmDialog";
import { Button } from "../components/ui/button";
import { Card, CardBody } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { ApiError, del, get, mediaUrl, patch } from "../lib/api";

interface Work {
  id: string;
  title: string;
  updated_at: string;
  media_url?: string;
}

function WorkModal({
  work,
  onClose,
}: {
  work: Work;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState(work.title);
  const renameM = useMutation({
    mutationFn: (t: string) => patch(`/api/works/${work.id}`, { title: t }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["works"] });
      setRenaming(false);
    },
  });
  const delM = useMutation({
    mutationFn: () => del(`/api/works/${work.id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["works"] });
      onClose();
    },
  });
  // 删除二次确认：不用系统原生 confirm（Electron 里按钮是英文的），用应用内中文确认
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [showBgm, setShowBgm] = useState(false);
  const [publishOk, setPublishOk] = useState(false);

  return (
    <div
      className="fixed inset-0 z-50 bg-ink/45 flex items-center justify-center p-6"
      onClick={onClose}
    >
      <div
        className="card w-full max-w-[720px] max-h-[88vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="p-6 border-b border-line flex items-center justify-between">
          {renaming ? (
            <div className="flex gap-2 flex-1 mr-3">
              <Input
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="flex-1"
              />
              <Button
                size="sm"
                onClick={() => renameM.mutate(name)}
                disabled={renameM.isPending || !name.trim()}
              >
                保存
              </Button>
            </div>
          ) : (
            <div className="text-lg font-extrabold truncate mr-3">
              {work.title || "未命名作品"}
            </div>
          )}
          <button
            onClick={onClose}
            className="w-9 h-9 rounded-full hover:bg-canvas flex items-center justify-center text-ink-soft shrink-0"
            aria-label="关闭"
          >
            <X size={18} />
          </button>
        </div>
        <div className="p-6">
          {work.media_url ? (
            <video
              src={mediaUrl(work.media_url)}
              controls
              className="w-full aspect-video bg-black rounded-2xl"
            />
          ) : (
            <div className="aspect-video bg-canvas rounded-2xl flex items-center justify-center text-ink-mute">
              <Play size={36} />
            </div>
          )}
          <div className="flex gap-2.5 mt-5 flex-wrap">
            <Button size="sm" onClick={() => setShowBgm(true)}>
              <Send size={14} />
              一键发送
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setName(work.title);
                setRenaming(true);
              }}
            >
              <Pencil size={14} />
              改名
            </Button>
            {!confirmingDelete ? (
              <Button
                variant="outline"
                size="sm"
                className="!text-red-600 !border-red-200 hover:!bg-red-50"
                onClick={() => setConfirmingDelete(true)}
                disabled={delM.isPending}
              >
                <Trash2 size={14} />
                删除
              </Button>
            ) : (
              <div className="flex items-center gap-2 text-sm">
                <span className="text-ink-mute">确定删除？做好的视频文件还留在电脑上。</span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setConfirmingDelete(false)}
                  disabled={delM.isPending}
                >
                  取消
                </Button>
                <Button
                  size="sm"
                  className="!bg-red-600 hover:!bg-red-700 !text-white"
                  onClick={() => delM.mutate()}
                  disabled={delM.isPending}
                >
                  {delM.isPending ? "删除中…" : "确认删除"}
                </Button>
              </div>
            )}
          </div>
          {delM.isError && (
            <div className="text-red-500 text-xs mt-2">
              删除失败：{(delM.error as ApiError).message}
            </div>
          )}
          {renameM.isError && (
            <div className="text-red-500 text-xs mt-2">
              {(renameM.error as ApiError).message}
            </div>
          )}
          {publishOk && (
            <div className="text-green-600 text-xs mt-2">
              已提交发布，去抖音查看作品。
            </div>
          )}
        </div>
      </div>
      {showBgm && work.media_url && (
        <BgmDialog
          videoPath={work.media_url}
          videoTitle={work.title || "未命名视频"}
          onClose={() => setShowBgm(false)}
          onPublished={() => setPublishOk(true)}
        />
      )}
    </div>
  );
}

export function Works() {
  const [openId, setOpenId] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["works"],
    queryFn: () => get<Work[]>("/api/works"),
  });
  const works = q.data ?? [];
  const current = works.find((w) => w.id === openId) ?? null;

  return (
    <div>
      <PageHeader title="我的作品" sub="做好的视频都在这里" backTo="/" />
      <div className="flex justify-end mt-2">
        <button
          onClick={() => q.refetch()}
          disabled={q.isFetching}
          className="flex items-center gap-1.5 text-[13px] text-ink-mute hover:text-primary transition-colors"
          title="手动刷新"
        >
          <RefreshCw size={15} className={q.isFetching ? "animate-spin" : ""} />
          刷新
        </button>
      </div>
      {q.isLoading ? (
        <div className="flex items-center gap-2 text-ink-mute text-sm py-16 justify-center">
          <Loader2 className="animate-spin" size={16} />
          正在加载…
        </div>
      ) : works.length === 0 ? (
        <Card className="mt-5">
          <CardBody className="p-10 text-center text-ink-mute text-sm">
            还没有作品，去做一条新视频吧
          </CardBody>
        </Card>
      ) : (
        <div className="grid grid-cols-3 gap-4 mt-5">
          {works.map((w) => (
            <button
              key={w.id}
              onClick={() => setOpenId(w.id)}
              className="card overflow-hidden text-left transition-all hover:-translate-y-1 hover:shadow-lift"
            >
              <MediaCover
                kind="video"
                src={w.media_url ? mediaUrl(w.media_url) : undefined}
                thumbSrc={mediaUrl(`/media/thumb/workfile/${w.id}`)}
                className="h-[150px]"
              >
                {!w.media_url && (
                  <div className="absolute inset-0 flex items-center justify-center">
                    <Play className="text-white/70" size={30} />
                  </div>
                )}
              </MediaCover>
              <div className="p-4">
                <div className="font-bold text-sm truncate">
                  {w.title || "未命名作品"}
                </div>
                <div className="text-ink-mute text-xs mt-1">
                  {w.updated_at?.slice(0, 16).replace("T", " ")}
                </div>
              </div>
            </button>
          ))}
        </div>
      )}
      {current && <WorkModal work={current} onClose={() => setOpenId(null)} />}
    </div>
  );
}
