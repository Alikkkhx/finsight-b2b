import { CircleCheck, CircleAlert, CircleHelp } from "lucide-react";
import { RefreshButton } from "../../components/refresh-button";
import type { Probe, SystemHealth } from "./read-health.ts";

function description(probe: Probe, database: boolean) {
  if (probe.state === "up") return database ? "Соединение с данными подтверждено" : "Сервис отвечает на запросы";
  if (probe.state === "dependency-down") return "Соединение с данными временно недоступно";
  if (probe.state === "unreachable") return database ? "Не удалось проверить доступность данных" : "Нет ответа от сервиса. Повторите проверку";
  if (probe.state === "invalid") return "Получен неожиданный ответ. Повторите проверку";
  return "Сервис вернул ошибку. Повторите проверку";
}
function StatusRow({ name, probe, database = false }: { name: string; probe: Probe; database?: boolean }) {
  const up = probe.state === "up";
  const down = probe.state === "dependency-down" || (!database && probe.state === "unreachable");
  const Icon = up ? CircleCheck : down ? CircleAlert : CircleHelp;
  return (
    <li className="status-row" data-state={probe.state}>
      <Icon className={up ? "status-icon good" : down ? "status-icon warning" : "status-icon"}
        size={20} strokeWidth={1.5} aria-hidden="true" />
      <div className="status-detail"><h3>{name}</h3><p>{description(probe, database)}</p></div>
      <span className={up ? "state-label good" : "state-label"}>{up ? (database ? "Доступно" : "Доступен") : down ? (database ? "Недоступно" : "Недоступен") : "Не подтверждено"}</span>
    </li>
  );
}
export function StatusPanel({ health }: { health: SystemHealth }) {
  const healthy = health.live.state === "up" && health.ready.state === "up";
  const title = healthy ? "Связь установлена" : health.ready.state === "dependency-down"
    ? "Данные временно недоступны" : health.live.state === "unreachable"
      ? "Нет связи с сервисом" : "Готовность не подтверждена";
  const Icon = healthy ? CircleCheck : CircleAlert;
  const time = new Intl.DateTimeFormat("ru-RU", { timeZone: "Asia/Almaty", hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(health.checkedAt));
  const requestId = health.ready.state !== "up" ? health.ready.requestId : health.live.state !== "up" ? health.live.requestId : null;
  return (
    <section className="status-panel" aria-labelledby="connection-title" aria-live="polite">
      <div className="connection-summary">
        <span className={healthy ? "summary-symbol good-surface" : "summary-symbol warning-surface"}>
          <Icon size={32} strokeWidth={1.5} aria-hidden="true" />
        </span>
        <p className="eyebrow">Соединение с платформой</p>
        <h2 id="connection-title">{title}</h2>
        <p className="summary-description">{healthy ? "Сервис аналитики и хранилище данных отвечают. Соединение готово к работе."
          : "Состояние обновится после повторной проверки. Доступность данных не подтверждена."}</p>
        <div className="connection-chain" aria-label="Путь проверки: интерфейс, сервис аналитики, данные">
          <span>Интерфейс</span><span aria-hidden="true" className="chain-line" /><span>Сервис</span><span aria-hidden="true" className="chain-line" /><span>Данные</span>
        </div>
      </div>
      <ul className="status-list" aria-label="Результаты проверки">
        <StatusRow name="Сервис аналитики" probe={health.live} />
        <StatusRow name="Хранилище данных" probe={health.ready} database />
      </ul>
      <div className="status-footer">
        <p>Проверено в <time dateTime={health.checkedAt}>{time}</time><span className="time-zone"> · Алматы, UTC+5</span></p>
        <RefreshButton />
      </div>
      {requestId && <p className="request-reference">Код обращения для диагностики: <code>{requestId}</code></p>}
    </section>
  );
}
