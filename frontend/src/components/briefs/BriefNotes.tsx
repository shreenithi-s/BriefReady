import Button from "@/components/ui/Button";
import type { BriefNarrative } from "@/types/brief";

export const noteFields = ["overview_notes", "objective_notes"] as const;
export type NoteField = (typeof noteFields)[number];
export type NoteValues = Record<NoteField, string>;

const noteLabels: Record<NoteField, string> = {
  overview_notes: "Overview notes",
  objective_notes: "Objective notes",
};

export function noteValues(narrative?: BriefNarrative): NoteValues {
  return {
    overview_notes: narrative?.overview_notes ?? "",
    objective_notes: narrative?.objective_notes ?? "",
  };
}

export default function BriefNotes({
  values, saved, conflicts, disabled, readOnly, dirty, onChange, onSave, onDiscard, onReconcile,
}: {
  values: NoteValues;
  saved: NoteValues;
  conflicts: NoteField[];
  disabled: boolean;
  readOnly: boolean;
  dirty: boolean;
  onChange: (field: NoteField, value: string) => void;
  onSave: () => void;
  onDiscard: () => void;
  onReconcile: () => void;
}) {
  return (
    <form
      aria-labelledby="brief-notes-heading"
      className="min-w-0 space-y-4 border border-border bg-surface p-4 sm:p-6"
      onSubmit={(event) => { event.preventDefault(); onSave(); }}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 id="brief-notes-heading" className="text-lg font-medium">User-authored notes</h3>
          <p className="mt-1 text-sm text-muted">These notes sit outside client-confirmed scope.</p>
        </div>
        {dirty && (
          <p role="status" className="text-xs text-[#d9aa75]">
            <span className="font-medium">Unsaved changes.</span> Edits stay in this tab until saved.
          </p>
        )}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {noteFields.map((field) => {
          const compare = conflicts.includes(field);
          return (
            <div key={field} className="min-w-0 space-y-2">
              <label htmlFor={`brief-${field}`} className="block text-sm font-medium">{noteLabels[field]}</label>
              <textarea
                id={`brief-${field}`}
                aria-describedby={compare ? `brief-saved-${field}` : undefined}
                className="block w-full resize-y border border-border bg-background px-3 py-2 text-sm leading-6 text-foreground"
                maxLength={4000}
                rows={4}
                value={values[field]}
                readOnly={disabled || readOnly}
                onChange={(event) => onChange(field, event.target.value)}
              />
              {compare && (
                <p id={`brief-saved-${field}`} className="whitespace-pre-wrap border-l border-border pl-3 text-sm text-muted">
                  <span className="block font-medium text-foreground">Latest saved value</span>
                  {saved[field] || "Empty"}
                </p>
              )}
            </div>
          );
        })}
      </div>
      <div className="flex flex-wrap gap-2">
        {conflicts.length > 0 && (
          <Button disabled={disabled} onClick={onReconcile}>Keep my changes for review</Button>
        )}
        {conflicts.length === 0 && (
          <Button type="submit" disabled={!dirty || disabled || readOnly}>Save notes</Button>
        )}
        {dirty && (
          <Button variant="secondary" disabled={disabled} onClick={onDiscard}>
            {conflicts.length > 0 ? "Use latest saved notes" : "Discard unsaved changes"}
          </Button>
        )}
      </div>
    </form>
  );
}
