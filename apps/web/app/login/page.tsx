import type { Metadata } from "next";
import { LoginForm } from "../../features/auth/login-form";

export const metadata: Metadata = { title: "Вход" };

export default function LoginPage() {
  return <>
    <div className="page-heading">
      <h1>Вход в FinSight AI</h1>
      <p>Используйте учётную запись вашей организации</p>
    </div>
    <LoginForm />
  </>;
}
