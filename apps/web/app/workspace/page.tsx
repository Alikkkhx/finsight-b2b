import type { Metadata } from "next";
import { connection } from "next/server";
import { WorkspaceSession } from "../../features/auth/workspace-session";

export const metadata: Metadata = { title: "Рабочее пространство" };

export default async function WorkspacePage() {
  await connection();
  return <>
    <div className="page-heading"><h1>Рабочее пространство</h1></div>
    <WorkspaceSession />
  </>;
}
