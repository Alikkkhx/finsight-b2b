"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, PanelsTopLeft } from "lucide-react";

export function Navigation() {
  const path = usePathname();
  const workspace = path === "/workspace" || path === "/login" ? "page"
    : path.startsWith("/workspace/") ? "location" : undefined;
  return <nav className="nav-links" aria-label="Основная навигация">
    <Link href="/" className="nav-link" aria-current={path === "/" ? "page" : undefined}>
      <Activity size={18} strokeWidth={1.5} aria-hidden="true" />Состояние системы
    </Link>
    <Link href="/workspace" className="nav-link" aria-current={workspace}>
      <PanelsTopLeft size={18} strokeWidth={1.5} aria-hidden="true" />Рабочее пространство
    </Link>
  </nav>;
}
