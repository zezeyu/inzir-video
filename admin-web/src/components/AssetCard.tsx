// 素材卡片：封面缩略图为视觉主体（≥60% 整卡面积，F-04）。
// 悬停上浮 + 遮罩快捷操作（PRD 5.2）；处理中占位 + 类型图标灰底。

import type { CSSProperties } from "react";
import { Play, ImageIcon, Eye, Pencil, PauseCircle } from "lucide-react";
import type { Asset } from "../api/types";

function formatDuration(sec: number | null): string {
  if (sec == null) return "";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / 1024 ** 3).toFixed(1)}GB`;
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 ** 2).toFixed(1)}MB`;
  return `${Math.max(1, Math.round(bytes / 1024))}KB`;
}

export default function AssetCard({
  asset,
  selected,
  selecting,
  onToggle,
  onPreview,
  onEdit,
  onQuickStatus,
}: {
  asset: Asset;
  selected: boolean;
  selecting: boolean;
  onToggle: (id: string) => void;
  onPreview: (asset: Asset) => void;
  onEdit: (asset: Asset) => void;
  onQuickStatus: (asset: Asset) => void;
}) {
  const processing = asset.status === "processing";
  const disabled = asset.status === "disabled";

  const cardStyle: CSSProperties = {
    background: "var(--fill-2)",
    borderRadius: "var(--radius-card)",
    boxShadow: selected ? "0 0 0 2px var(--brand-600)" : "var(--shadow-card)",
    overflow: "hidden",
    cursor: "pointer",
    position: "relative",
    opacity: disabled ? 0.6 : 1,
    transition: "transform var(--motion-fast) var(--motion-ease), box-shadow var(--motion-fast) var(--motion-ease)",
  };

  return (
    <div
      className="asset-card card-hover"
      style={cardStyle}
      onClick={() => onPreview(asset)}
    >
      {/* 多选勾选框（PRD 6.5 素材卡片） */}
      {selecting && (
        <div
          style={{ position: "absolute", top: 8, left: 8, zIndex: 6 }}
          onClick={(e) => {
            e.stopPropagation();
            onToggle(asset.id);
          }}
        >
          <span
            style={{
              width: 22,
              height: 22,
              borderRadius: 6,
              display: "grid",
              placeItems: "center",
              background: selected ? "var(--brand-600)" : "rgba(255,255,255,0.92)",
              border: selected ? "none" : "1px solid var(--border-1)",
              color: "#fff",
              fontSize: 13,
            }}
          >
            {selected ? "✓" : ""}
          </span>
        </div>
      )}

      {/* 封面主体：4:3，占整卡面积 ≥60% */}
      <div
        style={{
          position: "relative",
          aspectRatio: "4 / 3",
          background: "var(--fill-1)",
          overflow: "hidden",
        }}
      >
        {asset.thumb_url && !processing ? (
          <img
            src={asset.thumb_url}
            alt={asset.name}
            loading="lazy"
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover", // 中心裁切，绝不拉伸（硬约束）
              display: "block",
            }}
          />
        ) : (
          <div
            style={{
              width: "100%",
              height: "100%",
              display: "grid",
              placeItems: "center",
              background:
                "linear-gradient(135deg, var(--fill-1), #ECEEF3)",
            }}
          >
            {asset.kind === "video" ? (
              <Play size={34} color="var(--text-3)" />
            ) : (
              <ImageIcon size={34} color="var(--text-3)" />
            )}
          </div>
        )}

        {/* 处理中角标 */}
        {processing && (
          <div
            className="caption-2"
            style={{
              position: "absolute",
              top: 8,
              right: 8,
              background: "rgba(31,35,41,0.72)",
              color: "#fff",
              padding: "2px 8px",
              borderRadius: "var(--radius-chip)",
            }}
          >
            处理中…
          </div>
        )}

        {/* 视频时长角标 */}
        {asset.kind === "video" && asset.duration != null && !processing && (
          <div
            className="caption-2 tabular"
            style={{
              position: "absolute",
              bottom: 8,
              right: 8,
              background: "rgba(31,35,41,0.72)",
              color: "#fff",
              padding: "1px 6px",
              borderRadius: "var(--radius-chip)",
            }}
          >
            {formatDuration(asset.duration)}
          </div>
        )}

        {/* 悬停遮罩：预览 / 编辑 / 停用启用 */}
        <div
          className="asset-mask"
          style={{
            position: "absolute",
            inset: 0,
            background: "rgba(31,35,41,0.42)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 10,
            opacity: 0,
            transition: "opacity var(--motion-fast)",
          }}
          onClick={(e) => e.stopPropagation()}
        >
          <MaskButton icon={<Eye size={16} />} label="预览" onClick={() => onPreview(asset)} />
          <MaskButton icon={<Pencil size={16} />} label="编辑" onClick={() => onEdit(asset)} />
          <MaskButton
            icon={<PauseCircle size={16} />}
            label={disabled ? "启用" : "停用"}
            onClick={() => onQuickStatus(asset)}
          />
        </div>
      </div>

      {/* 底部信息条：名称 + 类型角标（+ 大小） */}
      <div style={{ padding: "8px 10px 10px" }}>
        <div
          className="body-strong"
          style={{
            fontSize: 14,
            lineHeight: "20px",
            display: "-webkit-box",
            WebkitLineClamp: 2,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
            wordBreak: "break-all",
          }}
          title={asset.name}
        >
          {asset.name}
        </div>
        <div
          style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 4 }}
          className="caption-2"
        >
          <span
            style={{
              color: asset.kind === "video" ? "var(--brand-600)" : "#0891B2",
              background: asset.kind === "video" ? "var(--brand-50)" : "#ECFEFF",
              padding: "0 6px",
              borderRadius: "var(--radius-chip)",
            }}
          >
            {asset.kind === "video" ? "视频" : "图片"}
          </span>
          <span style={{ color: "var(--text-3)" }}>{formatSize(asset.file_size)}</span>
          {disabled && (
            <span style={{ color: "var(--text-3)", marginLeft: "auto" }}>已停用</span>
          )}
        </div>
      </div>
    </div>
  );
}

function MaskButton({
  icon,
  label,
  onClick,
}: {
  icon: React.ReactNode;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      style={{
        border: "none",
        background: "rgba(255,255,255,0.94)",
        borderRadius: 8,
        padding: "6px 10px",
        display: "inline-flex",
        alignItems: "center",
        gap: 4,
        cursor: "pointer",
        fontSize: 12,
        color: "var(--text-1)",
        fontWeight: 500,
      }}
    >
      {icon}
      {label}
    </button>
  );
}
