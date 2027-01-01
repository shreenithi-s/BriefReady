import type { ButtonHTMLAttributes } from "react";

interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary";
}

export default function Button({
  variant = "primary",
  className = "",
  type = "button",
  children,
  ...props
}: ButtonProps) {
  const base =
    "inline-flex min-h-11 items-center justify-center gap-2 " +
    "px-5 py-3 text-sm font-medium transition-colors " +
    "focus-visible:outline-2 focus-visible:outline-offset-4 " +
    "focus-visible:outline-accent disabled:cursor-not-allowed " +
    "disabled:opacity-50 motion-reduce:transition-none";

  const variants = {
    primary:
      "border border-accent bg-accent text-[#111310] hover:bg-[#dce8bd]",
    secondary:
      "border border-border bg-transparent text-foreground hover:border-accent",
  };

  return (
    <button
      type={type}
      className={`${base} ${variants[variant]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
