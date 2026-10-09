import avatar1 from "../assets/avatars/avatar-1.png";
import avatar2 from "../assets/avatars/avatar-2.png";
import avatar3 from "../assets/avatars/avatar-3.png";
import avatar4 from "../assets/avatars/avatar-4.png";
import avatar5 from "../assets/avatars/avatar-5.png";
import avatar6 from "../assets/avatars/avatar-6.png";
import avatar7 from "../assets/avatars/avatar-7.png";
import avatar8 from "../assets/avatars/avatar-8.png";

/** 技术名前缀 → 中文昵称 */
const NICKNAMES: Record<string, string> = {
  Xiaoxiao: "晓晓",
  Xiaoyi: "晓伊",
  Yunyang: "云扬",
  Yunjian: "云健",
  Yunxi: "云希",
  Yunxia: "云夏",
  Xiaobei: "晓北",
  Xiaoshuang: "晓双",
  Xiaoyan: "晓燕",
  Xiaozhen: "晓臻",
  Xiaomeng: "晓梦",
  Xiaorui: "晓睿",
  Xiaochen: "晓辰",
  Xiaohan: "晓涵",
  Xiaomo: "晓墨",
  Xiaoyou: "晓悠",
  Yunze: "云泽",
  Yunye: "云野",
};

/**
 * 技术名（如 XiaoxiaoNeural / XiaoxiaoMultilingualNeural-V2）转中文昵称。
 * 映射不到时回退为去掉后缀的原名，保证总有顺眼的展示名。
 */
export function voiceNickname(name: string): string {
  const base = name
    .replace(/Multilingual/gi, "")
    .replace(/Neural/gi, "")
    .replace(/[-_]?V\d+$/i, "")
    .replace(/[-_]+$/, "")
    .trim();
  return NICKNAMES[base] ?? base ?? name;
}

/**
 * 8 张卡通头像固定对应 8 个常用音色（按归一化技术名匹配），男女对应：
 * 女声（晓晓/晓伊/晓北/晓双）→ avatar-1/3/7/5；男声（云健/云希/云夏/云扬）→ avatar-2/4/6/8。
 * 其余音色返回 null，调用方用话筒图标占位。
 */
const AVATAR_BY_VOICE: Record<string, string> = {
  Xiaoxiao: avatar1, // 女
  Xiaoyi: avatar3, // 女
  Xiaobei: avatar7, // 女
  Xiaoshuang: avatar5, // 女
  Yunjian: avatar2, // 男
  Yunxi: avatar4, // 男
  Yunxia: avatar6, // 男（YunxiaNeural-Male）
  Yunyang: avatar8, // 男
};

function baseName(id: string): string {
  return id
    .replace(/Multilingual/gi, "")
    .replace(/Neural/gi, "")
    .replace(/[-_]?V\d+$/i, "")
    .replace(/-(Female|Male)$/i, "")
    .replace(/[-_]+$/, "")
    .trim();
}

export function voiceAvatar(id: string): string | null {
  const base = baseName(id);
  // id 可能是 "zh-CN-XiaoxiaoNeural-Female" 或 "Xiaoxiao" 等多种格式，取最后一段匹配
  const tail = base.split("-").pop() ?? base;
  return AVATAR_BY_VOICE[tail] ?? AVATAR_BY_VOICE[base] ?? null;
}
