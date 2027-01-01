import { Suspense } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import Logo from "@/components/ui/Logo";
import GoogleSignIn from "@/components/auth/GoogleSignIn";
import PasswordSignIn from "@/components/auth/PasswordSignIn";
import { demoSignupEnabled, emailPasswordEnabled, googleEnabled } from "@/lib/auth/server";
import { returnPath, signInPath, signUpPath } from "@/lib/auth/paths";

const messages = {
  callback: "We couldn’t complete sign-in. Start again from this page.",
  expired: "Your session ended. Sign in again and review any interrupted work before resubmitting it.",
  invalid: "Couldn’t sign in. Check your email and password and try again.",
  registration: "Couldn’t create an account. Check your details, or sign in if you already have an account.",
  unavailable: "Sign-in is temporarily unavailable. Try again in a moment.",
};

type Params = { next?: string | string[]; reason?: string | string[]; mode?: string | string[] };

async function SignInContent({ searchParams }: { searchParams: Promise<Params> }) {
  const { next, reason, mode } = await searchParams;
  const destination = returnPath(next);
  const password = emailPasswordEnabled();
  const signup = demoSignupEnabled();
  const register = signup && mode === "register";
  const google = !register && googleEnabled();
  const message = typeof reason === "string" && Object.hasOwn(messages, reason)
    ? messages[reason as keyof typeof messages]
    : null;

  return (
    <div className="min-h-dvh">
      <header className="border-b border-border">
        <div className="container-main flex min-h-20 items-center justify-between gap-4">
          <Logo />
          <Link href="/" className="inline-flex items-center gap-2 text-sm text-muted hover:text-foreground">
            <ArrowLeft size={16} aria-hidden="true" /> Back to home
          </Link>
        </div>
      </header>
      <main className="technical-grid">
        <div className="container-main grid min-h-[calc(100dvh-5rem)] content-center py-16">
          <section aria-labelledby="sign-in-title" className="mx-auto w-full max-w-lg border border-border bg-surface p-6 sm:p-10">
            <h1 id="sign-in-title" className="text-4xl font-medium tracking-tight sm:text-5xl">
              {register ? "Create a demo account for " : "Sign in to "}
              <span className="editorial text-accent">BriefReady.</span>
            </h1>
            <p className="mt-5 leading-7 text-muted">
              {register ? "Use an email address you control. Work with sample project data in this demo."
                : "Open your private workspace to create projects, review requirements, and export briefs."}
            </p>
            {message && <p role="alert" className="mt-6 border-l-2 border-accent pl-4 text-sm leading-6">{message}</p>}
            <div className="mt-8">
              {password && (
                <>
                  <PasswordSignIn key={register ? "register" : "login"} next={destination} register={register} />
                  {signup ? (
                    <Link className="mt-4 inline-block text-sm text-accent underline" href={register ? signInPath(destination) : signUpPath(destination)}>
                      {register ? "Already have an account? Sign in" : "Create a demo account"}
                    </Link>
                  ) : <p className="mt-4 text-sm leading-6 text-muted">Use the account provided by the demo organizer.</p>}
                </>
              )}
              {google && (
                <div className={password ? "mt-6 border-t border-border pt-6" : undefined}>
                  <GoogleSignIn next={returnPath(next)} />
                  <p className="mt-4 text-sm leading-6 text-muted">New to BriefReady? Continuing with Google creates your account.</p>
                </div>
              )}
              {!password && !google && (
                <p role="status" className="border-t border-border pt-5 text-sm leading-6 text-muted">
                  Sign-in will be available once it’s configured for this workspace.
                </p>
              )}
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}

export default function SignInPage({ searchParams }: { searchParams: Promise<Params> }) {
  return (
    <Suspense fallback={<p className="container-main py-14" role="status">Loading sign-in…</p>}>
      <SignInContent searchParams={searchParams} />
    </Suspense>
  );
}
