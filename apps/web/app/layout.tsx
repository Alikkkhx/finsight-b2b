import type { Metadata } from "next";
import Link from "next/link";
import { Navigation } from "../components/navigation";
import "@fontsource-variable/ibm-plex-sans";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "FinSight AI — состояние системы", template: "%s — FinSight AI" },
  description: "Состояние соединения с аналитической платформой FinSight AI",
  robots: { index: false, follow: false },
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="ru"><body>
      <a href="#main" className="skip-link">Перейти к содержимому</a>
      <div className="app-shell">
        <aside className="sidebar">
          <Link href="/" className="wordmark" aria-label="FinSight AI, главная">FinSight<span> AI</span></Link>
          <p className="brand-description">Банковская аналитика</p>
          <Navigation />
          <div className="environment"><span className="environment-dot" aria-hidden="true" /><div>
            <p>Демонстрационная среда</p><span>Синтетические данные</span>
          </div></div>
        </aside>
        <div className="workspace">
          <header className="topbar"><span>Рабочее пространство</span><span className="topbar-note">FinSight AI</span></header>
          <main id="main" tabIndex={-1}>{children}</main>
          <footer className="app-footer">FinSight AI<span>Проверяемая банковская аналитика</span></footer>
        </div>
      </div>
    </body></html>
  );
}
