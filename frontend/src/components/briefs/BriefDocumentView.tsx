import { ChevronDown } from "lucide-react";
import { briefSections, type BriefSection } from "@/lib/brief-document";
import type { ProjectBrief } from "@/types/brief";

function SectionContent({ section }: { section: BriefSection }) {
  return (
    <ul className="space-y-3">
      {section.items.map((item, index) => (
        <li key={index} className="min-w-0 space-y-1.5">
          {item.title && <h4 className="break-words text-sm font-medium text-foreground">{item.title}</h4>}
          {item.text !== undefined && (
            <p className="whitespace-pre-wrap text-sm leading-6 text-foreground">
              {section.checklist && <span className="mr-2 text-accent" aria-hidden="true">□</span>}
              {item.text}
            </p>
          )}
          {item.meta && <p className="break-words text-xs leading-5 text-muted">{item.meta}</p>}
          {item.evidence?.map((quote, index) => (
            <blockquote key={index} className="border-l border-border pl-3 text-xs leading-5 text-muted whitespace-pre-wrap">
              {quote}
            </blockquote>
          ))}
        </li>
      ))}
    </ul>
  );
}

export default function BriefDocumentView({ brief }: { brief: ProjectBrief }) {
  const { snapshot } = brief;
  const date = brief.generated_at.slice(0, 10);
  return (
    <article className="min-w-0 border border-border bg-background" aria-label="Saved brief document">
      <header className="space-y-3 border-b border-border bg-surface px-4 py-6 sm:px-7">
        <h3 className="break-words text-2xl font-medium sm:text-3xl">{snapshot.title}</h3>
        <p className="break-words text-sm text-muted">{snapshot.project_type} · {snapshot.domain}</p>
        <p className="text-xs text-muted">Snapshot generated <time dateTime={brief.generated_at}>{date}</time></p>
      </header>
      <div className="divide-y divide-border px-4 sm:px-7">
        {briefSections(brief).map((section) => section.collapsible ? (
          <details key={section.title} className="group">
            <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-3 py-3 text-sm font-medium text-foreground [&::-webkit-details-marker]:hidden">
              <span>{section.title} <span className="ml-1 text-xs font-normal text-muted">({section.items.length})</span></span>
              <ChevronDown size={16} aria-hidden="true" className="shrink-0 text-muted group-open:rotate-180" />
            </summary>
            <div className="pb-5"><SectionContent section={section} /></div>
          </details>
        ) : (
          <section key={section.title} className="space-y-3 py-5">
            <h3 className="text-base font-semibold text-accent">{section.title}</h3>
            <SectionContent section={section} />
          </section>
        ))}
      </div>
    </article>
  );
}
