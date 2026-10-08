import * as React from "react";
import { cn } from "../../lib/utils";

const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => (
  <input
    ref={ref}
    className={cn(
      "w-full rounded-xl border border-line bg-white px-4 py-3 text-[15px]",
      "placeholder:text-ink-mute focus:border-primary focus:outline-none",
      "focus:ring-2 focus:ring-primary/20 transition-shadow",
      className,
    )}
    {...props}
  />
));
Input.displayName = "Input";

const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(
      "w-full rounded-xl border border-line bg-white px-4 py-3 text-[15px] leading-relaxed",
      "placeholder:text-ink-mute focus:border-primary focus:outline-none",
      "focus:ring-2 focus:ring-primary/20 transition-shadow min-h-[120px]",
      className,
    )}
    {...props}
  />
));
Textarea.displayName = "Textarea";

export { Input, Textarea };
