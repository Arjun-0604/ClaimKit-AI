import { ShieldCheck } from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/utils";

export function Logo({ className, light }: { className?: string; light?: boolean }) {
  return (
    <Link href="/" className={cn("flex items-center gap-2 font-semibold tracking-tight", light ? "text-white" : "text-navy-900", className)}>
      <span className={cn("flex h-8 w-8 items-center justify-center rounded-lg", light ? "bg-white/10" : "bg-navy-900")}>
        <ShieldCheck className="h-5 w-5 text-emerald-400" aria-hidden />
      </span>
      <span className="text-lg">ClaimKit <span className="text-emerald-500">AI</span></span>
    </Link>
  );
}
