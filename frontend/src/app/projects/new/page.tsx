import { Suspense } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import WorkspacePage from "@/components/auth/WorkspacePage";
import Footer from "@/components/layout/Footer";
import NewProjectForm from "@/components/projects/NewProjectForm";

export default function NewProjectPage() {
  return (
    <Suspense fallback={<p className="container-main py-14" role="status">Loading workspace…</p>}>
      <WorkspacePage path="/projects/new">
        <main className="container-main py-14">
          <Link
            href="/projects"
            prefetch={false}
            className="inline-flex items-center gap-2 text-sm text-muted"
          >
            <ArrowLeft size={16} /> Back to workspace
          </Link>

          <div className="mt-10 grid gap-12 lg:grid-cols-[0.8fr_1.2fr]">
            <div>
              <p className="eyebrow">01 / New project</p>
              <h1 className="mt-5 text-5xl font-medium tracking-tight">
                It starts with
                <br />
                <span className="editorial text-accent">
                  a request.
                </span>
              </h1>
              <p className="mt-6 max-w-md leading-8 text-muted">
                Share the original client request. BriefReady will
                help identify the decisions that need clarification
                before execution.
              </p>

              <div className="mt-8 border-l-2 border-accent pl-5 text-sm leading-7 text-muted">
                Missing information will be treated as uncertainty,
                not silently invented.
              </div>
            </div>

            <div className="border border-border bg-surface p-6 sm:p-10">
              <NewProjectForm />
            </div>
          </div>
        </main>
        <Footer workspace />
      </WorkspacePage>
    </Suspense>
  );
}
