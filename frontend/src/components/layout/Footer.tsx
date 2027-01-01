import Link from "next/link";
import Logo from "@/components/ui/Logo";

export default function Footer({ workspace = false }: { workspace?: boolean }) {
  return (
    <footer className="border-t border-border py-10">
      <div className="container-main flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Logo />
          <p className="mt-2 text-sm text-muted">
            Clarity before commitment.
          </p>
        </div>
        <div className="flex gap-6 text-sm text-muted">
          <Link href="/#process">Process</Link>
          {workspace && <Link href="/projects" prefetch={false}>Previous projects</Link>}
        </div>
      </div>
    </footer>
  );
}
