"use client";

import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { cn } from "@/lib/utils";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "normal" | "small" | "icon";
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { className, variant = "primary", size = "normal", ...props }, ref,
) {
  return <button ref={ref} className={cn("button", `button-${variant}`, `button-${size}`, className)} {...props} />;
});

export function Dialog({ open, onOpenChange, title, description, children }: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="dialog-overlay" />
        <DialogPrimitive.Content className="dialog-content">
          <div className="dialog-heading">
            <div>
              <DialogPrimitive.Title className="dialog-title">{title}</DialogPrimitive.Title>
              <DialogPrimitive.Description className="muted">{description}</DialogPrimitive.Description>
            </div>
            <DialogPrimitive.Close asChild>
              <Button variant="ghost" size="icon" aria-label="Close dialog"><X size={18} /></Button>
            </DialogPrimitive.Close>
          </div>
          {children}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const label: Record<string, string> = {
    queued: "Queued", running: "Running", awaiting_approval: "Awaiting approval",
    completed: "Completed", rejected: "Rejected", failed: "Failed", pending: "Pending",
    approved: "Approved", skipped: "Skipped", interrupted: "Paused",
  };
  return <span className={cn("status-badge", `status-${status.replace(/[^a-z_]/g, "")}`)}><span className="status-dot" />{label[status] || status.replaceAll("_", " ")}</span>;
}
