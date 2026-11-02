"use client";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return <section className="message-panel" role="alert"><p className="eyebrow">FinSight AI</p>
    <h1>Не удалось загрузить страницу</h1><p>Повторите попытку. Если ошибка сохраняется, обратитесь к администратору.</p>
    <button type="button" className="button" onClick={reset}>Попробовать снова</button></section>;
}
