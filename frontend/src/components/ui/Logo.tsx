import Link from "next/link";

export default function Logo() {
  return (
    <Link
      href="/"
      aria-label="BriefReady home"
      className="text-2xl font-bold tracking-[-0.07em]"
    >
      briefready<span className="text-accent">.</span>
    </Link>
  );
}
