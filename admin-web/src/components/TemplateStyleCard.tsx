// 样式卡片（PRD 5.4 / 附录 A）：真实渲染 + 图例 + 状态。
// 同一组件供后台画廊（hover 操作）与预览复用，视觉完全一致。

import type { CSSProperties } from "react";
import type { EnumsPayload, Template } from "../api/types";
import { ElementLegend, SubtitleText, TitleBar } from "./renderers";

export function renderSubtitle(enums: EnumsPayload, id: string) {
  return enums.subtitle_templates.find((t) => t.id === id) ?? null;
}
export function renderTitle(enums: EnumsPayload, id: string) {
  if (!id) return null;
  return enums.title_styles.find((t) => t.id === id) ?? null;
}
function voiceOf(enums: EnumsPayload, id: string) {
  return enums.voice_templates.find((t) => t.id === id) ?? null;
}
function transitionOf(enums: EnumsPayload, id: string) {
  return enums.transitions.find((t) => t.id === id) ?? null;
}
function bgmOf(enums: EnumsPayload, id: string) {
  return enums.bgm_types.find((t) => t.id === id) ?? null;
}

/** 封面区底图：cover_url，未配置时用 accent 渐变兜底（PRD 5.4-2） */
export function coverBackground(t: Pick<Template, "cover_url" | "accent">): CSSProperties {
  if (t.cover_url) {
    return {
      backgroundImage: `url(${t.cover_url})`,
      backgroundSize: "cover",
      backgroundPosition: "center",
    };
  }
  return {
    background: `linear-gradient(135deg, ${t.accent} 0%, #0F172A 78%)`,
  };
}

/** 封面区叠加层渲染（16:10 卡片与 16:9 画布共用） */
export function CoverOverlay({
  template,
  enums,
  width,
  height,
}: {
  template: Template;
  enums: EnumsPayload;
  width: number;
  height: number;
}) {
  const subtitle = renderSubtitle(enums, template.subtitle_template);
  const titleStyle = renderTitle(enums, template.title_style);
  return (
    <div
      style={{
        position: "relative",
        width,
        height,
        overflow: "hidden",
        ...coverBackground(template),
      }}
    >
      {/* 轻压暗，保证文字可读 */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "linear-gradient(180deg, rgba(0,0,0,0.28) 0%, rgba(0,0,0,0) 38%, rgba(0,0,0,0.42) 100%)",
        }}
      />
      {/* ① 顶部标题条：按 title_style 真实渲染 */}
      {titleStyle && (
        <div
          style={{
            position: "absolute",
            top: height * 0.08,
            left: height * 0.05,
            zIndex: 2,
          }}
        >
          <TitleBar style={titleStyle} canvasHeight={height} />
        </div>
      )}
      {/* ② 底部字幕：按 subtitle_template 真实渲染（字体/描边/关键词色块） */}
      {subtitle && (
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            bottom: height * 0.1,
            display: "flex",
            justifyContent: "center",
            zIndex: 2,
          }}
        >
          <SubtitleText template={subtitle} canvasHeight={height} />
        </div>
      )}
    </div>
  );
}

const STATUS_BADGE: Record<Template["status"], { text: string; bg: string; fg: string }> = {
  published: { text: "已上架", bg: "#D1FAE5", fg: "#047857" },
  draft: { text: "草稿", bg: "#FEF3C7", fg: "#B45309" },
  offline: { text: "已下架", bg: "#F5F6F8", fg: "#8F959E" },
};

export default function TemplateStyleCard({
  template,
  enums,
  selected = false,
  mode = "backend",
  onClick,
  actions,
}: {
  template: Template;
  enums: EnumsPayload;
  selected?: boolean;
  mode?: "backend" | "desktop";
  onClick?: () => void;
  actions?: React.ReactNode;
}) {
  const width = 320; // 最小宽 240，画廊主用 320
  const height = Math.round((width * 10) / 16); // 16:10 封面区
  const badge = STATUS_BADGE[template.status];
  const subtitle = renderSubtitle(enums, template.subtitle_template);
  const voice = voiceOf(enums, template.voice_template);
  const transition = transitionOf(enums, template.transition_id);
  const bgm = bgmOf(enums, template.bgm_type);
  const rhythmName =
    enums.rhythms.find((r) => r.id === template.rhythm)?.name ?? "";

  return (
    <div
      onClick={onClick}
      className="card-hover"
      style={{
        width,
        background: "var(--fill-2)",
        borderRadius: "var(--radius-card)",
        boxShadow: "var(--shadow-card)",
        border: selected
          ? "2px solid var(--brand-600)"
          : "2px solid transparent",
        overflow: "hidden",
        cursor: onClick ? "pointer" : "default",
        position: "relative",
        transition: "transform var(--motion-fast) var(--motion-ease), box-shadow var(--motion-fast) var(--motion-ease)",
      }}
      onMouseEnter={(e) => {
        if (mode === "backend") e.currentTarget.style.boxShadow = "var(--shadow-hover)";
      }}
      onMouseLeave={(e) => {
        e.currentTarget.style.boxShadow = "var(--shadow-card)";
      }}
    >
      {/* 选中态：左上角主色对勾（PRD 5.4-4） */}
      {selected && (
        <div
          style={{
            position: "absolute",
            top: 8,
            left: 8,
            zIndex: 5,
            width: 24,
            height: 24,
            borderRadius: "50%",
            background: "var(--brand-600)",
            color: "#fff",
            display: "grid",
            placeItems: "center",
            fontSize: 14,
          }}
        >
          ✓
        </div>
      )}
      <CoverOverlay template={template} enums={enums} width={width} height={height} />

      {/* ③ 要素图例：数据驱动一排可读（PRD 5.4-3） */}
      <div style={{ padding: "8px 12px 4px" }}>
        <ElementLegend
          rhythm={template.rhythm}
          rhythmName={rhythmName}
          transition={transition}
          voice={voice}
          bgmName={bgm?.name ?? ""}
          bgmVolume={template.bgm_volume}
          compact
        />
      </div>

      {/* 名称 + 状态角标 + 描述 */}
      <div style={{ padding: "6px 12px 12px" }}>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
          }}
        >
          <span
            className="body-strong"
            style={{
              fontSize: 15,
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
            }}
          >
            {template.icon} {template.name}
          </span>
          <span
            className="caption-2"
            style={{
              background: badge.bg,
              color: badge.fg,
              borderRadius: "var(--radius-chip)",
              padding: "1px 8px",
              flexShrink: 0,
            }}
          >
            {badge.text}
          </span>
        </div>
        <div
          className="caption"
          style={{
            color: "var(--text-3)",
            marginTop: 2,
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
          }}
        >
          {template.description || subtitle?.name || ""}
          {template.version ? ` · v${template.version}` : ""}
        </div>
      </div>

      {/* 后台模式：hover 操作区 */}
      {mode === "backend" && actions && (
        <div
          style={{
            position: "absolute",
            top: 8,
            right: 8,
            zIndex: 4,
            display: "flex",
            gap: 6,
            opacity: 0,
            transition: "opacity var(--motion-fast)",
          }}
          className="card-actions"
          onMouseEnter={(e) => (e.currentTarget.style.opacity = "1")}
        >
          {actions}
        </div>
      )}
      <style>{`
        .card-hover:hover .card-actions { opacity: 1 !important; }
      `}</style>
    </div>
  );
}
