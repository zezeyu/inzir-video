import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { PageHeader } from "../components/PageHeader";
import { MediaCover } from "../components/MediaCover";
import { Button } from "../components/ui/button";
import { Card, CardBody } from "../components/ui/card";
import { ApiError, del, get, mediaUrl, postForm } from "../lib/api";
import { cn } from "../lib/utils";

interface Material {
  id: string;
  name: string;
  kind: string;
  media_url: string;
  created_at?: string;
}

const KIND_FILTERS = [
  { id: "", name: "全部" },
  { id: "video", name: "视频" },
  { id: "image", name: "图片" },
];

export function Materials() {
  const [kind, setKind] = useState("");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const qc = useQueryClient();

  const q = useQuery({
    queryKey: ["materials", kind],
    queryFn: () => get<Material[]>(`/api/materials${kind ? `?kind=${kind}` : ""}`),
  });
  const delM = useMutation({
    mutationFn: (id: string) => del(`/api/materials/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["materials"] }),
  });

  const materials = q.data ?? [];

  const upload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploading(true);
    setError("");
    try {
      for (const f of Array.from(files)) {
        const form = new FormData();
        form.append("file", f);
        await postForm("/api/materials/upload", form);
      }
      qc.invalidateQueries({ queryKey: ["materials"] });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "上传失败，请稍后重试");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  return (
    <div>
      <PageHeader
        title="我的素材"
        sub="你上传的实拍视频、照片都在这里"
        backTo="/"
      />
      <div className="flex items-center justify-between mt-5">
        <div className="flex gap-2">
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
        <div>
          <input
            ref={fileRef}
            type="file"
            accept="video/*,image/*"
            multiple
            className="hidden"
            onChange={(e) => upload(e.target.files)}
          />
          <Button size="sm" onClick={() => fileRef.current?.click()} disabled={uploading}>
            {uploading ? (
              <Loader2 size={15} className="animate-spin" />
            ) : (
              <Upload size={15} />
            )}
            {uploading ? "正在上传…" : "从电脑上传"}
          </Button>
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded-xl bg-red-50 text-red-600 text-sm px-4 py-3">
          {error}
        </div>
      )}

      {q.isLoading ? (
        <div className="flex items-center gap-2 text-ink-mute text-sm py-16 justify-center">
          <Loader2 className="animate-spin" size={16} />
          正在加载…
        </div>
      ) : q.isError ? (
        <Card className="mt-5">
          <CardBody className="p-10 text-center text-sm">
            <div className="text-red-500">列表没加载出来，点左下角重试或重启应用</div>
            <div className="mt-3">
              <Button variant="outline" size="sm" onClick={() => q.refetch()}>
                重试
              </Button>
            </div>
          </CardBody>
        </Card>
      ) : materials.length === 0 ? (
        <Card className="mt-5">
          <CardBody className="p-10 text-center text-ink-mute text-sm">
            还没有素材，点右上角「从电脑上传」加几段吧
          </CardBody>
        </Card>
      ) : (
        <div className="grid grid-cols-4 gap-3.5 mt-5">
          {materials.map((m) => (
            <div
              key={m.id}
              className="card overflow-hidden group relative"
            >
              <MediaCover
                kind={m.kind}
                src={m.media_url ? mediaUrl(m.media_url) : undefined}
                thumbSrc={
                  m.kind === "video" ? mediaUrl(`/media/thumb/asset/${m.id}`) : undefined
                }
                className="h-[128px]"
              />
              <div className="p-3">
                <div className="text-[13px] font-bold truncate">{m.name}</div>
                <div className="text-ink-mute text-xs mt-0.5">
                  {m.kind === "video" ? "视频" : m.kind === "image" ? "图片" : m.kind}
                </div>
              </div>
              <button
                onClick={() => delM.mutate(m.id)}
                className="absolute top-2 right-2 w-8 h-8 rounded-full bg-white/90 shadow-soft items-center justify-center text-red-500 hidden group-hover:flex"
                aria-label="删除"
              >
                <Trash2 size={15} />
              </button>
            </div>
          ))}
        </div>
      )}
      <div className="hint">
        删除只把素材从列表里拿掉，不会动你电脑上的原文件。
      </div>
    </div>
  );
}
