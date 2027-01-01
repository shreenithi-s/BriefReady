"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowUpRight, FolderOpen } from "lucide-react";
import type { Project } from "@/types/project";
import { projectsApi } from "@/lib/api";
import Button from "@/components/ui/Button";

export default function ProjectList() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    projectsApi
      .list(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setProjects(data);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Unable to load projects.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [attempt]);

  if (loading) {
    return <p role="status" className="py-12 text-muted">Loading projects...</p>;
  }

  if (error) {
    return (
      <div className="border border-border p-8">
        <p role="alert" className="text-[#e28c85]">{error}</p>
        <Button
          className="mt-5"
          variant="secondary"
          onClick={() => {
            setError("");
            setLoading(true);
            setAttempt((value) => value + 1);
          }}
        >
          Retry
        </Button>
      </div>
    );
  }

  if (projects.length === 0) {
    return (
      <div className="border border-border p-12 text-center">
        <FolderOpen size={36} className="mx-auto text-accent" />
        <h2 className="mt-5 text-xl">No projects yet</h2>
        <p className="mt-3 text-muted">
          Create your first project to get started.
        </p>
        <Link href="/projects/new" prefetch={false} className="mt-6 inline-block text-accent">
          Create a project
        </Link>
      </div>
    );
  }

  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      {projects.map((project) => (
        <Link
          key={project.id}
          href={`/projects/${encodeURIComponent(project.id)}`}
          prefetch={false}
          className="border border-border bg-surface p-6 transition-colors hover:border-accent"
        >
          <div className="flex justify-between gap-4">
            <p className="eyebrow">{project.analysis ? "Analysis saved" : "Awaiting analysis"}</p>
            <ArrowUpRight size={18} className="shrink-0 text-accent" aria-hidden="true" />
          </div>

          <h2 className="mt-5 break-words text-xl font-medium">
            {project.title}
          </h2>

          <p className="mt-3 line-clamp-3 text-sm leading-6 text-muted">
            {project.original_request}
          </p>

          <div className="mt-7 border-t border-border pt-4">
            <p className="text-xs text-muted">
              Readiness from saved analysis
            </p>
            <p className="mt-2 text-2xl text-accent">
              {project.readiness_score === null
                ? "Not scored"
                : `${project.readiness_score}%`}
            </p>
            <p className="mt-4 text-sm font-medium text-accent">
              {project.analysis ? "Open project" : "Continue project"}
            </p>
          </div>
        </Link>
      ))}
    </div>
  );
}
