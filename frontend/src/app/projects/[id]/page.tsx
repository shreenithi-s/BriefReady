import { Suspense } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import WorkspacePage from "@/components/auth/WorkspacePage";
import Footer from "@/components/layout/Footer";
import ProjectOverview from "@/components/projects/ProjectOverview";

async function ProjectContent({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return (
    <WorkspacePage path={`/projects/${id}`}>
      <main className="container-main min-h-[70vh] py-14">
        <Link
          href="/projects"
          prefetch={false}
          className="mb-10 inline-flex items-center gap-2 text-sm text-muted"
        >
          <ArrowLeft size={16} /> Back to workspace
        </Link>

        <ProjectOverview key={id} id={id} />
      </main>
      <Footer workspace />
    </WorkspacePage>
  );
}

export default function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<p className="container-main py-14" role="status">Loading project…</p>}>
      <ProjectContent params={params} />
    </Suspense>
  );
}
