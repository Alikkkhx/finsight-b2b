import { ArrowLeft } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { WorkspaceSession } from "../../../features/auth/workspace-session";
import styles from "./page.module.css";

export const metadata: Metadata = { title: "Сотрудники" };

export default async function StaffPage() {
  await connection();
  return <>
    <div className="page-heading">
      <Link className={styles.back} href="/workspace">
        <ArrowLeft size={16} strokeWidth={1.5} aria-hidden="true" />
        Рабочее пространство
      </Link>
      <h1>Сотрудники</h1>
      <p>Учётные записи, роли и доступ к филиалам организации</p>
    </div>
    <WorkspaceSession staff />
  </>;
}
