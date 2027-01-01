import { Suspense } from "react";
import Link from "next/link";
import { Plus } from "lucide-react";
import WorkspacePage from "@/components/auth/WorkspacePage";
import Footer from "@/components/layout/Footer";
import ProjectList from "@/components/projects/ProjectList";

export default function ProjectsPage() {
  return (
    <Suspense fallback={<p className="container-main py-14" role="status">Loading workspace…</p>}>
      <WorkspacePage path="/projects">
        <main className="container-main min-h-[70vh] py-14">
          <p className="eyebrow">Your workspace</p>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-5">
            <h1 className="text-5xl font-medium tracking-tight">
              Projects<span className="text-accent">.</span>
            </h1>
            <Link
              href="/projects/new"
              prefetch={false}
              className="inline-flex items-center gap-2 rounded-sm bg-accent px-5 py-3 text-sm font-semibold text-background"
            >
              <Plus size={18} /> New project
            </Link>
          </div>
          <p className="mt-4 text-muted">
            Manage your project requests and requirement decisions.
          </p>

          <div className="mt-10">
            <ProjectList />
          </div>
        </main>
        <Footer workspace />
      </WorkspacePage>
    </Suspense>
  );
}
