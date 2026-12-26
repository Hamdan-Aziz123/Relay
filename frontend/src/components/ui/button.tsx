import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { Slot as SlotPrimitive } from "radix-ui";
import * as React from "react";

import { cn } from "@/lib/utils";

/**
 * Buttons from the design system board.
 * Rules: one primary action per view · the violet "ai" button only starts AI
 * work · destructive actions always ask for confirmation first.
 */
const buttonVariants = cva(
  "inline-flex shrink-0 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-control border font-medium transition-colors disabled:cursor-not-allowed disabled:border-border disabled:bg-border disabled:text-ink-disabled [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "border-primary bg-primary text-white hover:border-primary-hover hover:bg-primary-hover",
        secondary: "border-border bg-surface text-ink hover:bg-canvas",
        ghost: "border-transparent bg-transparent text-ink-secondary hover:bg-subtle",
        ai: "border-ai bg-ai text-white hover:border-ai-hover hover:bg-ai-hover",
        "ai-soft": "border-ai-border bg-ai-tint text-ai-ink hover:bg-[#ede0ff]",
        destructive: "border-danger bg-danger text-white hover:border-danger-hover hover:bg-danger-hover",
        "destructive-outline": "border-danger-border bg-surface text-danger-ink hover:bg-danger-bg",
      },
      size: {
        sm: "h-8 px-2.5 text-table",
        md: "h-9 px-3.5 text-body",
        lg: "h-11 px-[18px] text-body",
        icon: "size-9 p-0 text-ink-secondary",
        "icon-sm": "size-8 p-0 text-ink-secondary",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  /** Render the child element (e.g. a Next.js <Link>) with button styles. */
  asChild?: boolean;
  /** Shows a spinner and disables the button, e.g. "Saving…". */
  loading?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, loading = false, disabled, children, type, ...props }, ref) => {
    const classes = cn(buttonVariants({ variant, size }), className);
    if (asChild) {
      return (
        <SlotPrimitive.Slot ref={ref} className={classes} {...props}>
          {children}
        </SlotPrimitive.Slot>
      );
    }
    return (
      <button
        ref={ref}
        type={type ?? "button"}
        className={classes}
        disabled={disabled || loading}
        aria-busy={loading || undefined}
        {...props}
      >
        {loading ? <Loader2 className="animate-spin" aria-hidden="true" /> : null}
        {children}
      </button>
    );
  },
);
Button.displayName = "Button";

export { buttonVariants };
