import avatar1 from "../assets/avatars/avatar-1.png";
import avatar2 from "../assets/avatars/avatar-2.png";
import avatar3 from "../assets/avatars/avatar-3.png";
import avatar4 from "../assets/avatars/avatar-4.png";
import avatar5 from "../assets/avatars/avatar-5.png";
import avatar6 from "../assets/avatars/avatar-6.png";
import avatar7 from "../assets/avatars/avatar-7.png";
import avatar8 from "../assets/avatars/avatar-8.png";

const AVATARS = [
  avatar1,
  avatar2,
  avatar3,
  avatar4,
  avatar5,
  avatar6,
  avatar7,
  avatar8,
];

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
 * 按音色 id 稳定取 1..8 号卡通头像（import 打包进构建产物，file:// 下可用）。
 */
export function voiceAvatar(id: string): string {
  let h = 0;
  for (let i = 0; i < id.length; i++) {
    h = (h * 31 + id.charCodeAt(i)) >>> 0;
  }
  return AVATARS[h % AVATARS.length];
}
