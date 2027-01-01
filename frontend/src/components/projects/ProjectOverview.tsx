"use client";

import { useEffect, useState, useRef } from "react";
import { LoaderCircle, FileSearch, RefreshCw } from "lucide-react";
import type { Project } from "@/types/project";
import type { UncertaintyRadar } from "@/types/radar";
import { projectsApi } from "@/lib/api";
import { analysisApi } from "@/lib/analysis-api";
import Button from "@/components/ui/Button";
import RadarPanel from "@/components/radar/RadarPanel";
import ClarificationPanel from "@/components/clarifications/ClarificationPanel";
import ReadinessPanel from "@/components/readiness/ReadinessPanel";
import BriefPanel from "@/components/briefs/BriefPanel";

export default function ProjectOverview({ id }: { id: string }) {
  const [project, setProject] = useState<Project | null>(null);
  const [radar, setRadar] = useState<UncertaintyRadar | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [briefRefresh, setBriefRefresh] = useState(0);
  const lock = useRef(false);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const current = await projectsApi.get(id, controller.signal);
        if (controller.signal.aborted) return;

        setProject(current);

        const report = current.analysis
          ? await analysisApi.radar(id, controller.signal)
          : null;

        if (!controller.signal.aborted) setRadar(report);
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Unable to load project.");
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    void load();
    return () => controller.abort();
  }, [id, attempt]);

  function refresh() {
    setError("");
    setLoading(true);
    setRadar(null);
    setAttempt((value) => value + 1);
    refreshBrief();
  }

  function refreshBrief() {
    setBriefRefresh((value) => value + 1);
  }

  async function analyze() {
    if (lock.current || busy || loading) return;

    lock.current = true;
    setBusy(true);
    setError("");

    try {
      await analysisApi.analyze(id);
      refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed.");
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  if (loading && !project) {
    return (
      <p role="status" className="flex items-center gap-3 text-muted">
        <LoaderCircle className="animate-spin" size={18} />
        Loading project...
      </p>
    );
  }

  return (
    <div className="space-y-8">
      {loading && <p role="status" className="text-sm text-muted">Refreshing project...</p>}
      {error && (
        <div role="alert" className="border border-[#e28c85] p-5">
          <p className="text-[#e28c85]">{error}</p>
          <Button
            variant="secondary"
            className="mt-4"
            disabled={busy}
            onClick={refresh}
          >
            <RefreshCw size={16} /> Refresh project
          </Button>
        </div>
      )}

      {project && (
        <>
          <header>
            <p className="eyebrow">Project workspace / {project.status}</p>
            <h1 className="mt-4 break-words text-4xl font-medium sm:text-5xl">
              {project.title}
            </h1>
            <nav aria-label="Project sections" className="mt-4 flex flex-wrap gap-x-5 gap-y-3 text-sm text-accent">
              {project.analysis && <a href="#analysis" className="underline">Analysis</a>}
              {radar && <a href="#response-history" className="underline">Response history</a>}
              {radar && <a href="#readiness" className="underline">Readiness and scope</a>}
              <a href="#brief" className="underline">Open project brief</a>
            </nav>
          </header>

          <section className="border border-border bg-surface p-6">
            <h2 className="eyebrow">Original client request</h2>
            <p className="mt-4 whitespace-pre-wrap break-words leading-8">
              {project.original_request}
            </p>
          </section>

          {!project.analysis && (
            <section className="border border-border p-6">
              <h2 className="text-xl">Discover the requirements</h2>
              <p className="mt-3 max-w-xl text-sm leading-7 text-muted">
                Analyze the original request to discover confirmed
                decisions and missing information.
              </p>

              <Button
                className="mt-5"
                disabled={busy}
                onClick={analyze}
              >
                {busy ? (
                  <><LoaderCircle size={18} className="animate-spin" /> Analyzing...</>
                ) : (
                  <><FileSearch size={18} /> Analyze requirements</>
                )}
              </Button>

              {busy && (
                <p role="status" className="mt-4 text-sm text-muted">
                  AI analysis is in progress. Please do not submit again.
                </p>
              )}
            </section>
          )}

          {project.analysis && (
            <section id="analysis" className="border border-border p-6">
              <h2 className="eyebrow">Saved analysis summary</h2>
              <p className="mt-4 break-words leading-7">
                {project.analysis.summary}
              </p>

              <h3 className="mt-6 text-sm font-semibold">
                Identified deliverables
              </h3>
              <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-muted">
                {project.analysis.deliverables.map((item, index) => (
                  <li key={index} className="break-words">{item}</li>
                ))}
              </ul>
            </section>
          )}

          {radar && <RadarPanel radar={radar} />}

          {project.analysis && radar && (
            <ClarificationPanel
              projectId={id}
              onUpdated={refresh}
            />
          )}

          {project.analysis && radar && (
            <ReadinessPanel projectId={id} onSourceChanged={refreshBrief} />
          )}

          <BriefPanel projectId={id} projectTitle={project.title} refreshVersion={briefRefresh} />
        </>
      )}
    </div>
  );
}
