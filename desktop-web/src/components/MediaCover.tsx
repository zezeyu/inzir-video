import { Clapperboard, Image as ImageIcon, Music } from "lucide-react";
import { cn } from "../lib/utils";

/**
 * 媒体封面：按素材类型选正确的渲染方式。
 * - 视频：优先用服务端首帧缩略图（thumbSrc）；浏览器播不了 HEVC 等编码，
 *   不能靠 <video> 取首帧（还会往终端刷解码报错），没有缩略图才回退 <video>；
 * - 图片：背景图；
 * - 音频/缺失：渐变占位 + 类型图标。
 * children 会叠在最上层（调用方放名字条、选中角标等）。
 */
export function MediaCover({
  kind,
  src,
  thumbSrc,
  className,
  children,
}: {
  kind?: string;
  src?: string;
  /** 视频首帧缩略图地址（/media/thumb/...），有则优先用 */
  thumbSrc?: string;
  className?: string;
  children?: React.ReactNode;
}) {
  const isVideo = kind && kind !== "image" && kind !== "audio";
  return (
    <div className={cn("relative overflow-hidden bg-primary-tint/60", className)}>
      {src && kind === "image" ? (
        <div
          className="absolute inset-0 bg-cover bg-center"
          style={{ backgroundImage: `url(${src})` }}
        />
      ) : isVideo && thumbSrc ? (
        <img
          src={thumbSrc}
          alt=""
          className="absolute inset-0 h-full w-full object-cover"
          draggable={false}
        />
      ) : src && isVideo ? (
        <video
          src={src}
          preload="metadata"
          muted
          playsInline
          disablePictureInPicture
          className="absolute inset-0 h-full w-full object-cover"
        />
      ) : (
        <div className="absolute inset-0 bg-gradient-to-br from-[#8AA6DC] to-[#4B6CB7] flex items-center justify-center">
          {kind === "audio" ? (
            <Music className="text-white/70" size={28} />
          ) : kind === "image" ? (
            <ImageIcon className="text-white/70" size={28} />
          ) : (
            <Clapperboard className="text-white/70" size={28} />
          )}
        </div>
      )}
      {children}
    </div>
  );
}
