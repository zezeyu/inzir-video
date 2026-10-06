// 上传区：点击选择 + 整屏拖拽（F-01），带格式/大小说明（PRD 6.5）。

import { useRef, useState } from "react";
import { Upload, Video, Image as ImageIcon } from "lucide-react";

export default function UploadZone({
  onFiles,
  compact = false,
}: {
  onFiles: (files: File[]) => void;
  compact?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const pick = (list: FileList | null) => {
    if (!list || list.length === 0) return;
    onFiles(Array.from(list));
  };

  return (
    <div
      onClick={() => inputRef.current?.click()}
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        pick(e.dataTransfer.files);
      }}
      style={{
        border: `2px dashed ${dragging ? "var(--brand-600)" : "var(--border-1)"}`,
        background: dragging ? "var(--brand-50)" : "transparent",
        borderRadius: "var(--radius-card)",
        display: "grid",
        placeItems: "center",
        textAlign: "center",
        padding: compact ? "20px 12px" : "40px 16px",
        cursor: "pointer",
        transform: dragging ? "scale(1.02)" : "none",
        transition: "all var(--motion-fast) var(--motion-ease)",
        color: "var(--text-2)",
      }}
    >
      <input
        ref={inputRef}
        type="file"
        multiple
        accept=".mp4,.mov,.webm,.jpg,.jpeg,.png,.webp"
        style={{ display: "none" }}
        onChange={(e) => {
          pick(e.target.files);
          e.target.value = "";
        }}
      />
      <div style={{ display: "grid", justifyItems: "center", gap: 8 }}>
        <div
          style={{
            width: 44,
            height: 44,
            borderRadius: "50%",
            background: "var(--brand-50)",
            display: "grid",
            placeItems: "center",
          }}
        >
          <Upload size={20} color="var(--brand-600)" />
        </div>
        <span className="body-strong">拖拽视频 / 图片到这里上传</span>
        <span className="caption" style={{ color: "var(--text-3)" }}>
          <Video size={13} style={{ verticalAlign: -2 }} /> mp4 / mov / webm ≤ 500MB
          <span style={{ margin: "0 8px" }}>·</span>
          <ImageIcon size={13} style={{ verticalAlign: -2 }} /> jpg / png / webp ≤ 20MB
          <span style={{ margin: "0 8px" }}>·</span>
          单次最多 20 个
        </span>
      </div>
    </div>
  );
}
