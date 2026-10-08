import { Check } from "lucide-react";
import { cn } from "../lib/utils";

/**
 * 封面卡（素材/模板/作品共用）：选中态 = 描边 + 对勾角标。
 * 点卡即选，无需额外确认按钮。
 */
export function CoverCard({
  selected,
  onToggle,
  cover,
  duration,
  title,
  sub,
  className,
}: {
  selected?: boolean;
  onToggle?: () => void;
  cover?: string;
  duration?: string;
  title?: string;
  sub?: string;
  className?: string;
}) {
  return (
    <button
      onClick={onToggle}
      className={cn(
        "card overflow-hidden text-left transition-all hover:-translate-y-[3px] hover:shadow-lift relative",
        selected
          ? "ring-2 ring-primary ring-offset-2 ring-offset-canvas"
          : "border-[1.5px] border-transparent hover:border-primary/30",
        className,
      )}
    >
      <div
        className="h-[132px] relative bg-cover bg-center"
        style={
          cover
            ? { backgroundImage: `url(${cover})` }
            : {
                background:
                  "linear-gradient(140deg,#4B6CB7,#8AA6DC)",
              }
        }
      >
        {selected && (
          <div className="absolute top-2 right-2 w-6 h-6 rounded-full bg-primary flex items-center justify-center shadow-primary">
            <Check size={14} strokeWidth={3} className="text-white" />
          </div>
        )}
        {duration && (
          <span className="absolute right-2.5 bottom-2.5 bg-black/55 text-white text-[11px] rounded-md px-2 py-0.5">
            {duration}
          </span>
        )}
      </div>
      {(title || sub) && (
        <div className="px-4 pt-3.5 pb-1.5">
          {title && (
            <div className="text-sm font-bold leading-relaxed line-clamp-2">
              {title}
            </div>
          )}
          {sub && <div className="text-ink-mute text-xs mt-1.5">{sub}</div>}
        </div>
      )}
    </button>
  );
}
