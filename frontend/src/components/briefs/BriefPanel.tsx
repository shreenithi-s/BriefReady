"use client";

import { useEffect, useRef, useState } from "react";
import { Copy, Download, FileText, RefreshCw } from "lucide-react";
import Button from "@/components/ui/Button";
import { useWorkspaceAccount } from "@/components/auth/WorkspaceSession";
import { ApiError } from "@/lib/api";
import { briefApi } from "@/lib/brief-api";
import { briefStatusLabels, briefToText } from "@/lib/brief-document";
import type { BriefNarrative, BriefRead } from "@/types/brief";
import BriefDocumentView from "./BriefDocumentView";
import BriefNotes, { noteFields, noteValues, type NoteField, type NoteValues } from "./BriefNotes";

interface LocalNotes {
  editRevision: string;
  base: NoteValues;
  values: NoteValues;
}

interface View {
  key: string;
  current: BriefRead | null;
  error?: string;
}

type Action = "generate" | "save" | "copy" | "download";

// Keep notes across navigation in this tab, without writing client text to browser storage.
const retainedNotes = new Map<string, LocalNotes>();

const conflictMessages: Record<string, string> = {
  source_revision_conflict: "The project source changed. Refresh the brief and review the new snapshot.",
  edit_revision_conflict: "The saved brief changed elsewhere. Refresh to compare with the latest saved notes.",
  missing_analysis: "The project needs a saved analysis. Analyze the request, then refresh the brief.",
  acknowledgement_required: "Repeat generation after reviewing and explicitly confirming the action.",
  brief_not_generated: "Generate a structured brief before saving notes.",
};

function actionError(error: unknown) {
  const fallback = "The brief action failed. Try again.";
  if (!(error instanceof ApiError)) return { message: fallback, refresh: false };
  const conflict = error.code ? conflictMessages[error.code] : undefined;
  if (conflict) return { message: conflict, refresh: true };
  if (error.status === 0) {
    return { message: "The connection failed. Refresh the brief to check whether the action was saved.", refresh: true };
  }
  return { message: error.message, refresh: error.status === 409 || error.status >= 500 };
}

function sameBrief(first: BriefRead, second: BriefRead) {
  return first.status === second.status
    && first.current_source_revision === second.current_source_revision
    && first.edit_revision === second.edit_revision;
}

export default function BriefPanel({
  projectId, projectTitle, refreshVersion,
}: {
  projectId: string;
  projectTitle: string;
  refreshVersion: number;
}) {
  const [attempt, setAttempt] = useState(0);
  const [view, setView] = useState<View | null>(null);
  const account = useWorkspaceAccount();
  const notesKey = `${account}/${projectId}`;
  const [notes, setNotes] = useState(() => retainedNotes.get(notesKey) ?? null);
  const [action, setAction] = useState<Action | null>(null);
  const [feedback, setFeedback] = useState("");
  const [issue, setIssue] = useState<{ key: string; message: string; refresh: boolean } | null>(null);
  const [prepared, setPrepared] = useState<{ key: string; text: string } | null>(null);
  const actionController = useRef<AbortController | null>(null);
  const copyField = useRef<HTMLTextAreaElement>(null);
  const viewKey = `${refreshVersion}/${attempt}`;
  const current = view?.current;
  const document = current?.brief;
  const loading = view?.key !== viewKey;
  const issueCurrent = issue?.key === viewKey ? issue : null;
  const usable = !loading && !view?.error && !action && !issueCurrent?.refresh;
  const dirtyFields = notes ? noteFields.filter((field) => notes.values[field] !== notes.base[field]) : [];
  const dirty = dirtyFields.length > 0;
  const editConflict = dirty && !!current && notes?.editRevision !== current.edit_revision;
  const saved = noteValues(document?.narrative);
  const preparedText = !loading && !view?.error && !dirty && prepared?.key === viewKey ? prepared.text : null;

  useEffect(() => {
    if (!loading || action) return;
    const controller = new AbortController();
    briefApi.get(projectId, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setView({ key: viewKey, current: result });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setView((previous) => ({
          key: viewKey,
          current: previous?.current ?? null,
          error: error instanceof Error ? error.message : "Unable to load the brief.",
        }));
      });
    return () => controller.abort();
  }, [projectId, viewKey, loading, action]);

  useEffect(() => () => actionController.current?.abort(), []);

  useEffect(() => {
    if (!dirty) return;
    function preventUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = true;
    }
    window.addEventListener("beforeunload", preventUnload);
    return () => window.removeEventListener("beforeunload", preventUnload);
  }, [dirty]);

  useEffect(() => {
    if (preparedText) copyField.current?.focus();
  }, [preparedText]);

  function updateNotes(next: LocalNotes | null) {
    if (next && noteFields.some((field) => next.base[field] !== next.values[field])) {
      retainedNotes.set(notesKey, next);
      setNotes(next);
    } else {
      retainedNotes.delete(notesKey);
      setNotes(null);
    }
  }

  function changeNote(field: NoteField, value: string) {
    if (!document) return;
    const local = notes ?? { editRevision: document.edit_revision, base: saved, values: saved };
    updateNotes({ ...local, values: { ...local.values, [field]: value } });
    setFeedback("");
    setPrepared(null);
  }

  function discardNotes() {
    if (!window.confirm("Discard your unsaved brief notes?")) return;
    updateNotes(null);
    setFeedback("Showing the saved notes.");
  }

  function reconcileNotes() {
    if (!notes || !document || !usable) return;
    const values = { ...saved };
    for (const field of dirtyFields) values[field] = notes.values[field];
    updateNotes({ editRevision: document.edit_revision, base: saved, values });
    setFeedback("Your changes are ready for review. Save notes to apply them to the latest version.");
  }

  function refresh() {
    if (actionController.current || loading) return;
    setPrepared(null);
    setFeedback("");
    setAttempt((value) => value + 1);
  }

  async function runAction(kind: Action, execute: (signal: AbortSignal) => Promise<void>) {
    if (actionController.current || !usable) return;
    const controller = new AbortController();
    actionController.current = controller;
    setAction(kind);
    setFeedback("");
    setIssue(null);
    setPrepared(null);
    try {
      await execute(controller.signal);
    } catch (error) {
      if (!controller.signal.aborted) setIssue({ key: viewKey, ...actionError(error) });
    } finally {
      if (!controller.signal.aborted) {
        actionController.current = null;
        setAction(null);
      }
    }
  }

  function generate() {
    const revision = current?.current_source_revision;
    if (!current || !revision || !usable || editConflict || actionController.current) return;
    const acknowledge = current.status !== "not_generated";
    const prompt = current.status === "legacy"
      ? "Convert this legacy brief? Its original text will be archived."
      : "Regenerate the saved snapshot? Saved notes will carry over.";
    if (acknowledge && !window.confirm(dirty ? `${prompt} Unsaved notes will stay in this tab.` : prompt)) return;

    void runAction("generate", async (signal) => {
      const result = await briefApi.generate(projectId, revision, current.edit_revision, acknowledge, signal);
      if (signal.aborted) return;
      setView({ key: viewKey, current: result });
      if (notes && result.brief) {
        updateNotes({ ...notes, base: noteValues(result.brief.narrative), editRevision: result.brief.edit_revision });
      }
      setFeedback(acknowledge ? "Brief regeneration checked. Saved notes were kept." : "The brief was generated.");
    });
  }

  function save() {
    const revision = current?.current_source_revision;
    if (!current || !document || !revision || !notes || !dirty || editConflict || current.status === "stale") return;
    const narrative: Partial<BriefNarrative> = {};
    for (const field of dirtyFields) narrative[field] = notes.values[field] || null;
    void runAction("save", async (signal) => {
      const result = await briefApi.save(projectId, revision, document.edit_revision, narrative, signal);
      if (signal.aborted) return;
      setView({ key: viewKey, current: result });
      updateNotes(null);
      setFeedback("Brief notes saved.");
    });
  }

  function copy() {
    if (!current || dirty) return;
    void runAction("copy", async (signal) => {
      const checked = await briefApi.get(projectId, signal);
      if (signal.aborted) return;
      setView({ key: viewKey, current: checked });
      if (!sameBrief(current, checked)) {
        setFeedback("The brief changed. Review the refreshed status before copying.");
        return;
      }
      const text = briefToText(checked, projectTitle);
      try {
        await navigator.clipboard.writeText(text);
        if (!signal.aborted) setFeedback("Saved brief copied.");
      } catch {
        if (!signal.aborted) setPrepared({ key: viewKey, text });
      }
    });
  }

  function downloadPdf() {
    const revision = current?.current_source_revision;
    if (!current || !document || !revision || dirty ||
      (current.status !== "draft" && current.status !== "finalized")) return;

    void runAction("download", async (signal) => {
      const { blob, filename } = await briefApi.download(projectId, revision, document.edit_revision, signal);
      if (signal.aborted) return;

      const url = URL.createObjectURL(blob);
      const link = window.document.createElement("a");
      try {
        link.href = url;
        link.download = filename;
        window.document.body.append(link);
        link.click();
        setFeedback("PDF download started.");
      } finally {
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    });
  }

  async function copyPrepared() {
    if (!preparedText || actionController.current) return;
    const controller = new AbortController();
    actionController.current = controller;
    setAction("copy");
    setFeedback("");
    try {
      await navigator.clipboard.writeText(preparedText);
      if (controller.signal.aborted) return;
      setPrepared(null);
      setFeedback("Saved brief copied.");
    } catch {
      if (controller.signal.aborted) return;
      copyField.current?.focus();
      copyField.current?.select();
      setFeedback("Use your device’s copy shortcut to copy the selected text.");
    } finally {
      if (!controller.signal.aborted) {
        actionController.current = null;
        setAction(null);
      }
    }
  }

  const status = current?.status;
  const generationLabel = status === "legacy" ? "Convert legacy brief"
    : status === "not_generated" ? "Generate brief" : "Regenerate brief";
  const canGenerate = usable && !!current?.current_source_revision && !editConflict;
  const canDownload = usable && !dirty && !!document && !!current?.current_source_revision &&
    (status === "draft" || status === "finalized");

  return (
    <section id="brief" aria-labelledby="brief-heading" className="min-w-0 space-y-5 border-t border-border pt-10">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <FileText size={23} aria-hidden="true" className="shrink-0 text-accent" />
          <h2 id="brief-heading" className="text-3xl font-medium">Project brief</h2>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {status && (
            <span className={`border px-3 py-1.5 text-xs font-medium ${
              status === "finalized" ? "border-accent text-accent"
                : status === "stale" || status === "draft" ? "border-[#d9aa75] text-[#d9aa75]"
                : "border-border text-muted"
            }`}>{loading || view?.error ? "Last checked · " : ""}{briefStatusLabels[status]}</span>
          )}
          <Button variant="secondary" disabled={loading || !!action} onClick={refresh}>
            <RefreshCw size={15} aria-hidden="true" /> Refresh brief
          </Button>
        </div>
      </div>

      {loading && <p role="status" className="text-sm text-muted">{current ? "Checking brief freshness…" : "Loading project brief…"}</p>}
      {action && <p role="status" className="text-sm text-muted">{
        { generate: "Preparing the brief…", save: "Saving notes…", copy: "Checking the saved brief before copying…",
          download: "Preparing the PDF…" }[action]
      }</p>}
      {feedback && !action && <p role="status" className="text-sm text-accent">{feedback}</p>}
      {view?.error && <p role="alert" className="border border-[#e28c85] p-3 text-sm text-[#e28c85]">
        {view.error} Use Refresh brief to check the saved state.
      </p>}
      {issueCurrent && <p role="alert" className="border border-[#e28c85] p-3 text-sm text-[#e28c85]">{issueCurrent.message}</p>}
      {status === "stale" && <p role="status" className="border border-[#d9aa75] p-3 text-sm text-[#d9aa75]">
        The project changed after this snapshot was saved. Regenerate it before editing notes or downloading a PDF.
      </p>}
      {document && !document.snapshot.readiness.analysis_current && (
        <p role="status" className="border border-[#d9aa75] p-3 text-sm text-[#d9aa75]">
          Clarification analysis was pending at generation. The score reflects the last analysis, and affected requirements need review.
        </p>
      )}
      {document && document.snapshot.requirements.pending_review.length > 0 && (
        <a className="inline-block text-sm text-accent underline" href="#clarifications">
          Review pending requirements through client clarifications
        </a>
      )}
      {editConflict && <p role="alert" className="border border-[#d9aa75] p-3 text-sm text-[#d9aa75]">
        Another save changed this brief. Your unsaved notes are still in this tab. Compare the latest saved values and choose which notes to keep.
      </p>}
      {!current?.current_source_revision && current && <p className="text-sm text-muted">
        Analyze the original client request to generate a structured brief.
      </p>}

      {current && (
        <div className="flex flex-wrap gap-2">
          <Button disabled={!canGenerate} onClick={generate}>{generationLabel}</Button>
          {(document || status === "legacy") && (
            <Button variant="secondary" disabled={!usable || dirty} onClick={copy}>
              <Copy size={15} aria-hidden="true" />
              {status === "stale" ? "Copy stale snapshot" : status === "legacy" ? "Copy legacy brief" : "Copy saved brief"}
            </Button>
          )}
          {document && (
            <Button variant="secondary" disabled={!canDownload} onClick={downloadPdf}>
              <Download size={15} aria-hidden="true" /> Download PDF
            </Button>
          )}
          {dirty && <p className="basis-full text-xs text-muted">Save or discard unsaved notes before copying or downloading the brief.</p>}
        </div>
      )}

      {preparedText && (
        <div className="space-y-3 border border-border bg-surface p-4">
          <label htmlFor="brief-copy-text" className="block text-sm">
            Clipboard access needs another action. Copy the prepared text or select it and use your device’s copy shortcut.
          </label>
          <textarea ref={copyField} id="brief-copy-text" readOnly value={preparedText} rows={6}
            className="block w-full border border-border bg-background p-3 text-sm" />
          <Button disabled={!!action} onClick={copyPrepared}>Copy prepared text</Button>
        </div>
      )}

      {document && (
        <>
          <BriefNotes
            values={notes?.values ?? saved}
            saved={saved}
            conflicts={editConflict ? dirtyFields : []}
            disabled={!usable}
            readOnly={status === "stale"}
            dirty={dirty}
            onChange={changeNote}
            onSave={save}
            onDiscard={discardNotes}
            onReconcile={reconcileNotes}
          />
          <BriefDocumentView brief={document} />
        </>
      )}
      {current?.legacy_text !== null && current?.legacy_text !== undefined && (
        <details className="border border-border bg-surface p-4" open={status === "legacy" ? true : undefined}>
          <summary className="cursor-pointer text-sm font-medium">{status === "legacy" ? "Historical brief text" : "Archived legacy text"}</summary>
          <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-muted">{current.legacy_text}</p>
        </details>
      )}
    </section>
  );
}
