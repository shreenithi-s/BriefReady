import type { ReactNode } from "react";
import { redirect } from "next/navigation";
import Navbar from "@/components/layout/Navbar";
import { signInPath } from "@/lib/auth/paths";
import { readPageSession } from "@/lib/auth/server";
import WorkspaceSession from "./WorkspaceSession";

export default async function WorkspacePage({ path, children }: { path: string; children: ReactNode }) {
  const result = await readPageSession();
  if (result.status !== "valid") {
    redirect(signInPath(path, result.status === "unavailable" ? "unavailable" : undefined));
  }
  const { account } = result.session;
  return (
    <WorkspaceSession account={account} key={account}>
      <Navbar workspace />
      {children}
    </WorkspaceSession>
  );
}
