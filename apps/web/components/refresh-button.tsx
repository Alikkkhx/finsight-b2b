"use client";

import { useTransition } from "react";
import { useRouter } from "next/navigation";
import { RefreshCw } from "lucide-react";

export function RefreshButton() {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  return (
    <div className="refresh-control">
      <button className="button" type="button" disabled={pending} aria-busy={pending}
        onClick={() => startTransition(() => router.refresh())}>
        <RefreshCw size={16} strokeWidth={1.5} aria-hidden="true" />
        {pending ? "Проверяем соединение…" : "Проверить снова"}
      </button>
      <span className="sr-only" role="status">{pending ? "Проверяем соединение" : "Проверка завершена"}</span>
    </div>
  );
}
