// 与 docs/ADMIN_DEV.md 第 2/4 章字段一一对应的类型定义。
// 字段名 = 数据表字段名 = 桌面端模型字段名（云端下发零转换）。

export interface Envelope<T> {
  code: number;
  message: string;
  data: T;
}

export interface PageData<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export type AssetKind = "video" | "image";
export type AssetStatus = "processing" | "active" | "disabled";
export type SourceType = "local" | "uploaded" | "online" | "ai_generated";

export interface Asset {
  id: string;
  name: string;
  kind: AssetKind;
  category_id: string | null;
  tags: string[];
  file_size: number;
  format: string;
  thumb_url: string;
  duration: number | null;
  width: number | null;
  height: number | null;
  status: AssetStatus;
  source_type: SourceType;
  created_at: string | null;
  updated_at: string | null;
}

export interface AssetDetail extends Asset {
  file_key: string;
  file_url: string;
  cover_url: string;
  cover_time: number | null;
  merchant_profile_id: string | null;
  license_note: string;
  created_by: string | null;
  deleted_at: string | null;
}

export interface Category {
  id: string;
  name: string;
  parent_id: string | null;
  kind_scope: "video" | "image" | "all" | null;
  sort_order: number;
  asset_count: number;
  children?: Category[];
}

export interface Tag {
  id: string;
  name: string;
  usage_count: number;
  created_at: string | null;
}

export type TemplateStatus = "draft" | "published" | "offline";

export interface Template {
  id: string;
  code: string;
  name: string;
  description: string;
  icon: string;
  accent: string;
  cover_url: string;
  cover_key: string | null;
  subtitle_template: string;
  voice_template: string;
  transition: string;
  transition_id: string;
  clip_duration: number;
  clip_speed: number;
  bgm_type: string;
  bgm_volume: number;
  title_style: string;
  keywords: string[];
  rhythm: "fast" | "medium" | "slow";
  status: TemplateStatus;
  version: number;
  sort_order: number;
  has_draft?: boolean;
  changes?: Record<string, { from: unknown; to: unknown }>;
  created_at: string | null;
  updated_at: string | null;
}

// ---------------- 枚举（唯一数据源：/api/v1/enums，前端禁止硬编码）-----------

export interface SubtitleTemplate {
  id: string;
  name: string;
  font_family: string;
  params: {
    font_name?: string;
    font_size?: number;
    text_fore_color?: string;
    stroke_color?: string;
    stroke_width?: number;
    text_background_color?: boolean;
    rounded_subtitle_background?: boolean;
    subtitle_highlight_style?: string;
    subtitle_keyword_color?: string;
    subtitle_highlight_color?: string;
    subtitle_position?: string;
    subtitle_animation?: string;
    [key: string]: unknown;
  };
}

export interface VoiceTemplate {
  id: string;
  name: string;
  voice_name: string;
  voice_rate: number;
  voice_volume: number;
  tts_server: string;
}

export interface Transition {
  id: string;
  name: string;
  icon: string;
}

export interface TitleStyle {
  id: string;
  name: string;
  font_family: string;
  banner: string;
  bg_start: string;
  bg_end: string;
  text_color: string;
  stroke_color: string;
  stroke_width: number;
  accent: string;
  decorations: string[];
  animation: string;
  relative_size: number | null;
  y_ratio: number;
  display_seconds: number | null;
}

export interface BgmType {
  id: string;
  name: string;
  desc: string;
}

export interface WebFont {
  family: string;
  url: string;
}

export interface EnumsPayload {
  subtitle_templates: SubtitleTemplate[];
  voice_templates: VoiceTemplate[];
  transitions: Transition[];
  title_styles: TitleStyle[];
  bgm_types: BgmType[];
  rhythms: { id: string; name: string }[];
  fonts: WebFont[];
}

export interface Me {
  id: string;
  username: string;
  role: "admin" | "operator";
  status: string;
  last_login_at: string | null;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  role: string;
  username: string;
}

export interface AuditEntry {
  id: number;
  user_id: string | null;
  username: string;
  action: string;
  resource_type: string;
  resource_id: string;
  detail: Record<string, unknown>;
  ip: string;
  created_at: string | null;
}

export interface UploadResult {
  filename: string;
  success: boolean;
  asset: Asset | null;
  message: string;
}

// ---------------- 账号管理（C-05） -------------------------------------------

export interface AdminAccount {
  id: string;
  username: string;
  role: "admin" | "operator";
  role_name: string;
  status: "active" | "disabled";
  status_name: string;
  last_login_at: string | null;
  created_at: string | null;
}

// ---------------- BGM 曲库（C-02） -------------------------------------------

export interface BgmTrack {
  id: string;
  name: string;
  category: string;
  file_size: number;
  duration: number | null;
  license_note: string;
  status: "active" | "offline";
  status_name: string;
  sort_order: number;
  audio_url: string;
  created_at: string | null;
}
