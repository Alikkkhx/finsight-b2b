"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { StaffDirectory } from "../staff/directory";
import { authMessage, currentIdentity, roleLabels, sessionChannel, signOut, type Identity } from "./session";

export function WorkspaceSession({ staff = false }: { staff?: boolean }) {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [error, setError] = useState("");
  const [leaving, setLeaving] = useState(false);
  const checking = useRef(false);
  const signingOut = useRef(false);
  const active = useRef(false);
  const sessionGeneration = useRef(0);
  const check = useCallback(async () => {
    if (checking.current || signingOut.current || !active.current) return;
    checking.current = true;
    try {
      let started: number;
      do {
        started = sessionGeneration.current;
        try {
          const current = await currentIdentity();
          if (!active.current || signingOut.current || started !== sessionGeneration.current) continue;
          if (!current) {
            setIdentity(null);
            window.location.replace("/login");
            return;
          }
          setIdentity(current);
          setError("");
        } catch (failure) {
          if (active.current && !signingOut.current && started === sessionGeneration.current) {
            setIdentity(null);
            setError(authMessage(failure));
          }
        }
      } while (active.current && !signingOut.current && started !== sessionGeneration.current);
    } finally {
      checking.current = false;
    }
  }, []);

  const invalidateSession = useCallback(() => {
    sessionGeneration.current++;
    setIdentity(null);
    setError("");
    void check();
  }, [check]);

  useEffect(() => {
    sessionGeneration.current++;
    active.current = true;
    const visible = () => {
      if (document.visibilityState === "visible") void check();
    };
    const restored = (event: PageTransitionEvent) => {
      if (event.persisted) invalidateSession();
      else visible();
    };
    const channel = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(sessionChannel);
    if (channel) channel.onmessage = invalidateSession;
    const initial = window.setTimeout(() => { void check(); }, 0);
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("pageshow", restored);
    const timer = window.setInterval(visible, 60_000);
    return () => {
      active.current = false;
      window.clearTimeout(initial);
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("pageshow", restored);
      window.clearInterval(timer);
      channel?.close();
    };
  }, [check, invalidateSession]);

  async function exit() {
    if (signingOut.current) return;
    signingOut.current = true;
    setLeaving(true);
    setError("");
    try {
      await signOut();
      if (!active.current) return;
      setIdentity(null);
      window.location.replace("/login");
    } catch (failure) {
      if (!active.current) return;
      setError(authMessage(failure));
      setLeaving(false);
      signingOut.current = false;
    }
  }

  if (!identity) {
    return <section className="message-panel">
      {error
        ? <><p role="alert">{error}</p><button className="button" onClick={() => void check()}>Проверить доступ снова</button></>
        : <p role="status">Проверяем доступ к рабочему пространству</p>}
      <noscript><p>Для проверки доступа включите JavaScript в браузере</p></noscript>
    </section>;
  }
  const canManageStaff = identity.permissions.includes("users:manage");
  if (staff) {
    if (!canManageStaff) return <section className="message-panel">
      <h2>Доступ ограничен</h2>
      <p role="alert">Управлять сотрудниками может администратор организации</p>
    </section>;
    return <StaffDirectory
      key={`${identity.organization_id}/${identity.user_id}/${identity.authorization_version}`}
      identity={identity}
      onSessionChange={invalidateSession}
    />;
  }
  return <section className="status-panel identity-panel" aria-labelledby="identity-title">
    <div className="identity-heading">
      <h2 id="identity-title">Доступ к организации</h2>
      <button className="secondary-button" type="button" disabled={leaving} onClick={exit}>
        {leaving ? "Выходим…" : "Выйти"}
      </button>
    </div>
    <dl>
      <div><dt>Идентификатор организации</dt><dd className="identity-id">{identity.organization_id}</dd></div>
      <div><dt>Роли</dt><dd>{identity.roles.map(role => roleLabels[role]).join(", ") || "Роли не назначены"}</dd></div>
    </dl>
    {canManageStaff && <Link href="/workspace/staff" className="button">Сотрудники</Link>}
    {error && <p role="alert" className="auth-alert">{error}</p>}
  </section>;
}
