"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { authMessage, currentIdentity, roleLabels, sessionChannel, signOut, type Identity } from "./session";

export function WorkspaceSession() {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [error, setError] = useState("");
  const [leaving, setLeaving] = useState(false);
  const checking = useRef(false);
  const signingOut = useRef(false);
  const active = useRef(false);
  const check = useCallback(async () => {
    if (checking.current || signingOut.current) return;
    checking.current = true;
    try {
      const current = await currentIdentity();
      if (!active.current || signingOut.current) return;
      if (!current) {
        setIdentity(null);
        window.location.replace("/login");
        return;
      }
      setIdentity(current);
      setError("");
    } catch (failure) {
      if (active.current && !signingOut.current) {
        setIdentity(null);
        setError(authMessage(failure));
      }
    } finally {
      checking.current = false;
    }
  }, []);

  useEffect(() => {
    active.current = true;
    const visible = () => {
      if (document.visibilityState === "visible") void check();
    };
    const channel = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(sessionChannel);
    if (channel) channel.onmessage = () => { void check(); };
    const initial = window.setTimeout(() => { void check(); }, 0);
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("pageshow", visible);
    const timer = window.setInterval(visible, 60_000);
    return () => {
      active.current = false;
      window.clearTimeout(initial);
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("pageshow", visible);
      window.clearInterval(timer);
      channel?.close();
    };
  }, [check]);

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
    {error && <p role="alert" className="auth-alert">{error}</p>}
  </section>;
}
