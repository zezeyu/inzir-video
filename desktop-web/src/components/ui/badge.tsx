import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";
import { cn } from "../../lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-lg px-2.5 py-1 text-[11.5px] font-bold",
  {
    variants: {
      variant: {
        tint: "bg-primary-tint text-primary",
        success: "bg-green-50 text-success",
        mute: "bg-canvas text-ink-soft",
      },
    },
    defaultVariants: { variant: "tint" },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}

export { Badge, badgeVariants };
