import Link from "next/link";

export default function NotFound() {
  return <section className="message-panel"><p className="eyebrow">Ошибка 404</p><h1>Страница не найдена</h1>
    <p>Проверьте адрес или вернитесь к состоянию системы</p><Link className="button" href="/">На главную</Link></section>;
}
