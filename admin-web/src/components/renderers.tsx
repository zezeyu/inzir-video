// 模板效果真实渲染器 —— 样式卡片与实时预览画布共用（PRD 5.4 / T-07）。
//
// 渲染依据 = /api/v1/enums 下发的字幕样式参数与标题条样式参数，
// 一个 id 都不在前端硬编码；示例文案固定（PRD 5.4），保证跨模板可比。

import type { SubtitleTemplate, TitleStyle, VoiceTemplate, Transition } from "../api/types";

/** 固定示例文案（硬约束：跨模板对比用） */
export const SUBTITLE_SAMPLE = "今日推荐这款好物";
export const SUBTITLE_HIGHLIGHT = "这款好物"; // 示意图高亮段
export const TITLE_SAMPLE = "新店开业 全场 5 折";

/** 视频设计基准高度（桌面端字幕参数按 1080 高出图） */
const BASE_HEIGHT = 1080;

function scaleFont(size: number | undefined, canvasHeight: number, fallback: number) {
  const base = size ?? fallback;
  return Math.max(8, (base / BASE_HEIGHT) * canvasHeight);
}

// ---------------------------------------------------------------- 字幕

export function SubtitleText({
  template,
  canvasHeight,
  scale = 1,
}: {
  template: SubtitleTemplate;
  canvasHeight: number;
  scale?: number;
}) {
  const p = template.params;
  const fontSize = scaleFont(p.font_size, canvasHeight, 54) * scale;
  const stroke = (p.stroke_width ?? 0) * (canvasHeight / BASE_HEIGHT) * scale;
  const hasBlock = !!p.text_background_color;
  const rounded = !!p.rounded_subtitle_background;
  const highlightStyle = p.subtitle_highlight_style ?? "block";

  const textStyle: React.CSSProperties = {
    fontFamily: template.font_family || undefined,
    fontSize,
    fontWeight: 700,
    lineHeight: 1.25,
    color: p.text_fore_color || "#FFFFFF",
    padding: hasBlock ? `${fontSize * 0.18}px ${fontSize * 0.45}px` : 0,
    borderRadius: rounded && hasBlock ? fontSize * 0.3 : 0,
    background: hasBlock ? "rgba(0,0,0,0.55)" : "transparent",
    display: "inline-block",
    textShadow:
      stroke > 0
        ? `${stroke}px 0 0 ${p.stroke_color}, -${stroke}px 0 0 ${p.stroke_color}, 0 ${stroke}px 0 ${p.stroke_color}, 0 -${stroke}px 0 ${p.stroke_color}, ${stroke}px ${stroke}px 0 ${p.stroke_color}, -${stroke}px -${stroke}px 0 ${p.stroke_color}, ${stroke}px -${stroke}px 0 ${p.stroke_color}, -${stroke}px ${stroke}px 0 ${p.stroke_color}`
        : "0 2px 8px rgba(0,0,0,0.35)",
  };

  const head = SUBTITLE_SAMPLE.slice(
    0,
    SUBTITLE_SAMPLE.length - SUBTITLE_HIGHLIGHT.length
  );

  const highlightCss: React.CSSProperties =
    highlightStyle === "block"
      ? {
          background: p.subtitle_highlight_color || "#FFD60A",
          color: p.subtitle_keyword_color || "#FFFFFF",
          borderRadius: fontSize * 0.18,
          padding: `0 ${fontSize * 0.18}px`,
          margin: `0 ${fontSize * 0.1}px`,
          textShadow: "none",
          display: "inline-block",
          transform: "scale(1.06)",
        }
      : {
          color: p.subtitle_highlight_color || "#FFD60A",
        };

  return (
    <div style={{ textAlign: "center", maxWidth: "92%" }}>
      <span style={textStyle}>
        {head}
        <span style={highlightCss}>{SUBTITLE_HIGHLIGHT}</span>
      </span>
    </div>
  );
}

// ---------------------------------------------------------------- 标题条

function bannerStyle(style: TitleStyle, canvasHeight: number): React.CSSProperties {
  const fontSize =
    style.relative_size != null
      ? style.relative_size * canvasHeight // plain：短边比例（这里画布宽=短边近似）
      : canvasHeight * 0.062;
  const stroke = style.stroke_width * (canvasHeight / 400);

  const base: React.CSSProperties = {
    fontFamily: style.font_family || undefined,
    fontSize,
    fontWeight: 800,
    letterSpacing: "0.04em",
    color: style.text_color,
    lineHeight: 1.2,
    whiteSpace: "nowrap",
  };

  switch (style.banner) {
    case "slant_bar":
      return {
        ...base,
        background: `linear-gradient(100deg, ${style.bg_start}, ${style.bg_end})`,
        padding: `${fontSize * 0.28}px ${fontSize * 0.7}px`,
        borderRadius: fontSize * 0.16,
        transform: "skewX(-8deg)",
        boxShadow: `0 4px 12px ${style.bg_end}66`,
        textShadow: stroke ? `0 0 ${stroke}px ${style.stroke_color}` : undefined,
      };
    case "capsule":
      return {
        ...base,
        background: `linear-gradient(120deg, ${style.bg_start}, ${style.bg_end})`,
        padding: `${fontSize * 0.3}px ${fontSize * 0.85}px`,
        borderRadius: fontSize * 1.2,
        boxShadow: `0 6px 16px ${style.bg_end}55`,
        textShadow: stroke ? `0 0 ${stroke}px ${style.stroke_color}` : undefined,
      };
    case "glow_box":
      return {
        ...base,
        background: `linear-gradient(135deg, ${style.bg_start}, ${style.bg_end})`,
        padding: `${fontSize * 0.3}px ${fontSize * 0.8}px`,
        borderRadius: fontSize * 0.24,
        border: `1px solid ${style.accent}55`,
        boxShadow: `0 0 ${fontSize}px ${style.accent}66, inset 0 0 ${fontSize * 0.6}px #00000044`,
      };
    case "outline":
      return {
        ...base,
        background: `${style.bg_start}CC`,
        padding: `${fontSize * 0.28}px ${fontSize * 0.7}px`,
        borderRadius: fontSize * 0.2,
        border: `${Math.max(1, stroke)}px solid ${style.stroke_color}`,
        textShadow: `0 0 ${stroke * 2}px ${style.stroke_color}`,
        boxShadow: `0 0 ${fontSize * 0.8}px ${style.bg_start}`,
      };
    case "ink":
      return {
        ...base,
        background: `linear-gradient(90deg, ${style.bg_start}EE, ${style.bg_end}AA)`,
        padding: `${fontSize * 0.24}px ${fontSize * 0.9}px`,
        borderRadius: `${fontSize * 0.6}px ${fontSize * 0.2}px ${fontSize * 0.7}px ${fontSize * 0.25}px`,
        boxShadow: `0 4px 10px rgba(0,0,0,0.4)`,
        fontStyle: "normal",
      };
    case "plain":
    default:
      return {
        ...base,
        textShadow: `0 2px ${Math.max(2, stroke * 2)}px ${style.stroke_color}, 0 0 ${stroke * 3}px ${style.stroke_color}`,
      };
  }
}

export function TitleBar({
  style,
  canvasHeight,
}: {
  style: TitleStyle;
  canvasHeight: number;
}) {
  const css = bannerStyle(style, canvasHeight);
  const showStar = style.decorations.includes("star") && style.accent !== "#000000";
  return (
    <div style={{ display: "inline-block", position: "relative" }}>
      <span style={css}>{TITLE_SAMPLE}</span>
      {showStar && (
        <span
          style={{
            position: "absolute",
            top: -8,
            right: -14,
            color: style.accent,
            fontSize: css.fontSize as number,
            lineHeight: 1,
          }}
        >
          ✦
        </span>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- 要素图例（数据驱动）

export function ElementLegend({
  rhythm,
  rhythmName,
  transition,
  voice,
  bgmName,
  bgmVolume,
  compact = false,
}: {
  rhythm: "fast" | "medium" | "slow";
  rhythmName: string;
  transition: Transition | null;
  voice: VoiceTemplate | null;
  bgmName: string;
  bgmVolume: number;
  compact?: boolean;
}) {
  const dotCount = rhythm === "fast" ? 5 : rhythm === "medium" ? 3 : 2;
  const fontSize = compact ? 11 : 13;
  const filled = Math.max(1, Math.round(bgmVolume * 4));

  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: compact ? 10 : 16,
        fontSize,
        color: "var(--text-2)",
        flexWrap: "wrap",
      }}
    >
      {/* 节奏圆点 */}
      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
        <span style={{ display: "inline-flex", gap: 2 }}>
          {Array.from({ length: 5 }).map((_, i) => (
            <span
              key={i}
              style={{
                width: 6,
                height: 6,
                borderRadius: "50%",
                background: i < dotCount ? "var(--text-1)" : "var(--border-1)",
              }}
            />
          ))}
        </span>
        {rhythmName}
      </span>
      {/* 转场 */}
      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
        <span aria-hidden>⇄</span>
        {transition?.name ?? "硬切"}
      </span>
      {/* 配音 */}
      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
        <span aria-hidden>🎙</span>
        {voice?.name ?? ""}
      </span>
      {/* 配乐音量条 */}
      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
        <span style={{ display: "inline-flex", gap: 2, alignItems: "flex-end" }}>
          {[1, 2, 3, 4].map((i) => (
            <span
              key={i}
              style={{
                width: 4,
                height: 4 + i * 2.5,
                borderRadius: 1,
                background: i <= filled ? "var(--text-1)" : "var(--border-1)",
              }}
            />
          ))}
        </span>
        <span className="tabular">{bgmVolume.toFixed(2)}</span>
        {!compact && (
          <span style={{ color: "var(--text-3)" }}>{bgmName}</span>
        )}
      </span>
    </div>
  );
}
