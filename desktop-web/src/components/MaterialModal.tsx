import { useQuery } from "@tanstack/react-query";
import { Check, Loader2, X } from "lucide-react";
import { useState } from "react";
import { get, mediaUrl } from "../lib/api";
import { cn } from "../lib/utils";
import { Button } from "./ui/button";
import { MediaCover } from "./MediaCover";

interface Material {
  id: string;
  name: string;
  kind: string;
  media_url: string;
}

const KIND_FILTERS = [
  { id: "", name: "全部" },
  { id: "video", name: "视频" },
  { id: "image", name: "图片" },
];

/**
 * 素材弹窗：多选、类型筛选、吸顶操作条、点卡即选（无多余确认按钮）。
 */
export function MaterialModal({
  open,
  selected,
  onToggle,
  onClear,
  onClose,
}: {
  open: boolean;
  selected: string[];
  onToggle: (id: string) => void;
  onClear: () => void;
  onClose: () => void;
}) {
  const [kind, setKind] = useState("");
  const q = useQuery({
    queryKey: ["materials", kind],
    queryFn: () =>
      get<Material[]>(`/api/materials${kind ? `?kind=${kind}` : ""}`),
    enabled: open,
  });

  if (!open) return null;
  const materials = (q.data ?? []).filter(
    (material) => material.kind === "video" || material.kind === "image",
  );

  return (
    <div
      className="fixed inset-0 z-50 bg-ink/45 flex items-center justify-center p-6"
      onClick={onClose}
    >
      <div
        className="card w-full max-w-[880px] max-h-[84vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* 标题 + 筛选 */}
        <div className="px-7 pt-6 pb-4 border-b border-line">
          <div className="flex items-center justify-between">
            <div className="text-lg font-extrabold">选择素材</div>
            <button
              onClick={onClose}
              className="w-9 h-9 rounded-full hover:bg-canvas flex items-center justify-center text-ink-soft"
              aria-label="关闭"
            >
              <X size={18} />
            </button>
          </div>
          <div className="flex gap-2 mt-3.5">
            {KIND_FILTERS.map((f) => (
              <button
                key={f.id}
                onClick={() => setKind(f.id)}
                className={cn(
                  "px-4 py-1.5 rounded-full text-[13px] border transition-colors",
                  kind === f.id
                    ? "bg-primary border-primary text-white font-bold"
                    : "border-line text-ink-soft hover:border-primary/40",
                )}
              >
                {f.name}
              </button>
            ))}
          </div>
        </div>

        {/* 网格 */}
        <div className="flex-1 overflow-y-auto p-6">
          {q.isLoading ? (
            <div className="flex items-center justify-center gap-2 text-ink-mute text-sm py-16">
              <Loader2 className="animate-spin" size={16} />
              正在加载素材…
            </div>
          ) : materials.length === 0 ? (
            <div className="text-center text-ink-mute text-sm py-16">
              还没有素材，去「我的素材」里加几段吧
            </div>
          ) : (
            <div className="grid grid-cols-4 gap-3.5">
              {materials.map((m) => {
                const sel = selected.includes(m.id);
                return (
                  <button
                    key={m.id}
                    onClick={() => onToggle(m.id)}
                    className={cn(
                      "relative rounded-2xl overflow-hidden text-left transition-all hover:-translate-y-0.5",
                      sel
                        ? "ring-[2.5px] ring-primary ring-offset-2 ring-offset-white"
                        : "ring-1 ring-line",
                    )}
                    title={m.name}
                  >
                    <MediaCover
                      kind={m.kind}
                      src={m.media_url ? mediaUrl(m.media_url) : undefined}
                      thumbSrc={
                        m.kind === "video" ? mediaUrl(`/media/thumb/asset/${m.id}`) : undefined
                      }
                      className="h-[118px]"
                    >
                      <div className="absolute inset-x-0 bottom-0 px-2.5 py-1.5 bg-gradient-to-t from-black/60 to-transparent">
                        <div className="text-white text-xs truncate">{m.name}</div>
                      </div>
                      {sel && (
                        <div className="absolute top-2 right-2 w-6 h-6 rounded-full bg-primary flex items-center justify-center shadow-primary">
                          <Check size={14} strokeWidth={3} className="text-white" />
                        </div>
                      )}
                    </MediaCover>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* 吸顶操作条 */}
        <div className="sticky bottom-0 px-7 py-4 border-t border-line bg-white flex items-center justify-between">
          <div className="text-sm text-ink-soft">
            已选 <span className="text-primary font-extrabold">{selected.length}</span> 个
          </div>
          <div className="flex gap-2.5">
            <Button variant="ghost" size="sm" onClick={onClear}>
              清空已选
            </Button>
            <Button size="sm" onClick={onClose}>
              确定
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
