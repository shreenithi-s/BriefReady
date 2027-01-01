const stages = ["Discover", "Clarify", "Confirm", "Execute"];

export default function ProcessStrip() {
  return (
    <div className="border-y border-border">
      <div className="container-main grid grid-cols-2 md:grid-cols-4">
        {stages.map((stage, index) => (
          <div
            key={stage}
            className="flex items-center justify-center gap-3 py-5 font-mono text-xs uppercase tracking-widest text-muted"
          >
            <span className="text-accent">
              0{index + 1}
            </span>
            <span>/ {stage}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
