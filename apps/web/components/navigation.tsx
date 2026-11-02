"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity } from "lucide-react";

export function Navigation() {
  const path = usePathname();
  return <nav aria-label="Основная навигация"><Link href="/" className="nav-link" aria-current={path === "/" ? "page" : undefined}>
    <Activity size={18} strokeWidth={1.5} aria-hidden="true" />Состояние системы
  </Link></nav>;
}
