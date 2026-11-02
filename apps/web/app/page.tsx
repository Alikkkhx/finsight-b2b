import { connection } from "next/server";
import { systemHealth } from "../features/system-status/health.server";
import { StatusPanel } from "../features/system-status/status-panel";

export default async function Home() {
  await connection();
  const health = await systemHealth();
  return <>
    <div className="page-heading"><p className="eyebrow">Рабочая среда</p><h1>Состояние системы</h1>
      <p>Проверьте соединение с сервисом аналитики и данными</p></div>
    <StatusPanel health={health} />
    <p className="scope-note">Демонстрационная среда FinSight AI использует только синтетические данные. Аналитические разделы будут доступны по мере реализации платформы.</p>
  </>;
}
