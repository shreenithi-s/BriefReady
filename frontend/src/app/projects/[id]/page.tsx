import { Suspense } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import Navbar from "@/components/layout/Navbar";
import Footer from "@/components/layout/Footer";
import ProjectOverview from "@/components/projects/ProjectOverview";

async function ProjectContent({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return <ProjectOverview key={id} id={id} />;
}

export default function ProjectPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <>
      <Navbar />
      <main className="container-main min-h-[70vh] py-14">
        <Link
          href="/projects"
          className="mb-10 inline-flex items-center gap-2 text-sm text-muted"
        >
          <ArrowLeft size={16} /> Back to workspace
        </Link>

        <Suspense fallback={<p>Loading project...</p>}>
          <ProjectContent params={params} />
        </Suspense>
      </main>
      <Footer />
    </>
  );
}
