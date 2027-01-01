"use client";

import { useState, useRef } from "react";
import type { FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, LoaderCircle } from "lucide-react";
import { projectsApi } from "@/lib/api";
import Button from "@/components/ui/Button";

export default function NewProjectForm() {
  const router = useRouter();
  const submitting = useRef(false);

  const [title, setTitle] = useState("");
  const [request, setRequest] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (submitting.current) return;

    setError("");

    if (!title.trim() || request.trim().length < 3) {
      setError("Enter a project title and a valid client request.");
      return;
    }

    submitting.current = true;
    setBusy(true);

    try {
      const project = await projectsApi.create({
        title: title.trim(),
        original_request: request.trim(),
      });

      router.push(`/projects/${encodeURIComponent(project.id)}`);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to create the project.",
      );

      submitting.current = false;
      setBusy(false);
    }
  }

  const inputStyle =
    "w-full rounded-sm border border-border bg-background px-4 py-3 text-foreground placeholder:text-muted focus:border-accent focus:outline-none";

  return (
    <form onSubmit={handleSubmit} className="space-y-7">
      <div>
        <label htmlFor="title" className="mb-3 block text-sm font-medium">
          Project title
        </label>
        <input
          id="title"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          placeholder="e.g. Website redesign"
          maxLength={200}
          required
          disabled={busy}
          className={inputStyle}
        />
      </div>

      <div>
        <label htmlFor="request" className="mb-3 block text-sm font-medium">
          Original client request
        </label>
        <textarea
          id="request"
          value={request}
          onChange={(event) => setRequest(event.target.value)}
          placeholder="Paste your client's original message or describe the requested project..."
          minLength={3}
          maxLength={20000}
          rows={10}
          required
          disabled={busy}
          className={`${inputStyle} resize-y leading-7`}
        />
        <div className="mt-2 flex justify-between gap-4 text-xs text-muted">
          <span>Keep the original wording wherever possible.</span>
          <span>{request.length}/20000</span>
        </div>
      </div>

      {error && (
        <p role="alert" className="border border-[#e28c85] p-4 text-sm text-[#e28c85]">
          {error}
        </p>
      )}

      <Button type="submit" disabled={busy}>
        {busy ? (
          <>
            <LoaderCircle size={18} className="animate-spin" />
            Creating project...
          </>
        ) : (
          <>
            Create project <ArrowRight size={18} />
          </>
        )}
      </Button>
    </form>
  );
}
