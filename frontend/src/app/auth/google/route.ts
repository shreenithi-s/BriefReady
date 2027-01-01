import { NextRequest, NextResponse } from "next/server";
import { returnPath, signInPath } from "@/lib/auth/paths";
import { limitPublicAuth } from "@/lib/request-protection";
import { appOrigin, googleEnabled, privateError, requestAuth, sameOriginWrite } from "@/lib/auth/server";

export async function POST(request: NextRequest) {
  if (!sameOriginWrite(request)) return privateError(403, "invalid_origin", "This request must come from BriefReady.");
  const throttled = limitPublicAuth(request);
  if (throttled) return throttled;
  const auth = requestAuth(request);
  const next = returnPath(request.nextUrl.searchParams.get("next"));
  const unavailable = () => auth.finish(new NextResponse(null, {
    status: 303, headers: { Location: signInPath(next, "unavailable") },
  }));
  if (!googleEnabled() || !auth.client) return unavailable();

  try {
    const { data, error } = await auth.client.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: `${appOrigin()}/auth/callback`, skipBrowserRedirect: true },
    });
    if (error || !data.url) return unavailable();
    const provider = new URL(data.url);
    if (provider.origin !== new URL(process.env.SUPABASE_URL!).origin
      || provider.pathname !== "/auth/v1/authorize") return unavailable();

    auth.setCookie("briefready-return", next, { maxAge: 600 });
    return auth.finish(NextResponse.redirect(provider, 303));
  } catch {
    return unavailable();
  }
}
