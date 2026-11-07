"use client";

import { useRef, useState, type FormEvent } from "react";
import { authMessage, signIn } from "./session";

export function LoginForm() {
  const pending = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const password = form.elements.namedItem("password") as HTMLInputElement;
    pending.current = true;
    setBusy(true);
    setError("");
    try {
      await signIn({
        organization_slug: String(fields.get("organization_slug") ?? ""),
        email: String(fields.get("email") ?? ""),
        password: String(fields.get("password") ?? ""),
      });
      password.value = "";
      if (window.location.pathname === "/login") window.location.replace("/workspace");
    } catch (failure) {
      password.value = "";
      setError(authMessage(failure));
      setBusy(false);
      pending.current = false;
    }
  }

  return (
    <form className="auth-form" action="/login" method="post" onSubmit={submit}>
      <fieldset disabled={busy}>
        <div className="auth-field">
          <label htmlFor="organization">Код организации</label>
          <input id="organization" name="organization_slug" autoComplete="organization"
            autoCapitalize="none" spellCheck={false} maxLength={63}
            pattern="[a-z0-9]+(?:-[a-z0-9]+)*" required aria-describedby="organization-hint" />
          <p id="organization-hint">Код выдаёт администратор организации</p>
        </div>
        <div className="auth-field">
          <label htmlFor="email">Рабочий email</label>
          <input id="email" name="email" inputMode="email" autoComplete="username"
            autoCapitalize="none" spellCheck={false} maxLength={320} required />
        </div>
        <div className="auth-field">
          <label htmlFor="password">Пароль</label>
          <input id="password" name="password" type="password" autoComplete="current-password"
            maxLength={256} required />
        </div>
        {error && <p role="alert" className="auth-alert">{error}</p>}
        <button className="button" type="submit">{busy ? "Входим…" : "Войти"}</button>
      </fieldset>
      <noscript><p>Для входа включите JavaScript в браузере</p></noscript>
    </form>
  );
}
