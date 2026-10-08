import { Check } from "lucide-react";
import { cn } from "../lib/utils";

export interface Step {
  key: string;
  label: string;
}

/** 四步向导步骤条（照原型 v3）。 */
export function Stepper({
  steps,
  current,
  onGo,
}: {
  steps: Step[];
  current: number;
  onGo?: (n: number) => void;
}) {
  return (
    <div className="flex items-start my-7 relative">
      {steps.map((s, i) => {
        const n = i + 1;
        const done = n < current;
        const now = n === current;
        return (
          <div key={s.key} className="flex-1 flex items-start relative">
            {i > 0 && (
              <div
                className={cn(
                  "absolute top-[19px] right-1/2 w-full h-[2px]",
                  done || now ? "bg-primary" : "bg-line",
                )}
              />
            )}
            <button
              className="flex-1 text-center relative z-10 cursor-pointer"
              onClick={() => onGo?.(n)}
            >
              <div
                className={cn(
                  "w-[38px] h-[38px] rounded-full mx-auto mb-2.5 flex items-center justify-center font-extrabold text-[15px] transition-all border-2",
                  done && "bg-primary border-primary text-white",
                  now && "bg-white border-primary text-primary shadow-primary",
                  !done && !now && "bg-white border-line text-ink-mute",
                )}
              >
                {done ? <Check size={18} strokeWidth={3} /> : n}
              </div>
              <div
                className={cn(
                  "text-[13.5px]",
                  now ? "text-primary font-bold" : "text-ink-soft",
                )}
              >
                {s.label}
              </div>
            </button>
          </div>
        );
      })}
    </div>
  );
}
