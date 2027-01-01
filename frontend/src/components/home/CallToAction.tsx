import Link from "next/link";
import { ArrowUpRight } from "lucide-react";

export default function CallToAction() {
  return (
    <section className="container-main py-24 text-center">
      <p className="eyebrow">Your next project starts here</p>
      <h2 className="mt-5 text-5xl font-medium tracking-tight sm:text-6xl">
        Start clear.
        <br />
        <span className="editorial text-accent">
          Build better.
        </span>
      </h2>
      <p className="mx-auto mt-6 max-w-md leading-7 text-muted">
        Bring your client request. Leave with a clearer
        understanding of what needs to be built.
      </p>
      <Link
        href="/sign-in"
        prefetch={false}
        className="mt-8 inline-flex items-center gap-3 rounded-sm bg-accent px-6 py-4 text-sm font-semibold text-background hover:bg-[#dce8bf]"
      >
        Create your project <ArrowUpRight size={18} />
      </Link>
    </section>
  );
}
