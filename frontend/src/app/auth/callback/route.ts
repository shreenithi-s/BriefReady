import { NextRequest, NextResponse } from "next/server";
import { returnPath, signInPath } from "@/lib/auth/paths";
import { authThrottled, limitPublicAuth } from "@/lib/request-protection";
import { googleEnabled, requestAuth, verifySession } from "@/lib/auth/server";

export async function GET(request: NextRequest) {
  const throttled = limitPublicAuth(request);
  if (throttled) return throttled;
  const auth = requestAuth(request);
  const pending = request.cookies.get("briefready-return");
  const next = returnPath(pending?.value);
  const code = request.nextUrl.searchParams.get("code");

  const redirect = (location: string) => auth.finish(new NextResponse(null, {
    status: 303, headers: { Location: location },
  }));
  auth.setCookie("briefready-return", "", { maxAge: 0 });
  if (!pending || !code || code.length > 512 || request.nextUrl.searchParams.has("error")
    || !auth.client || !googleEnabled()) return redirect(signInPath(next, "callback"));

  try {
    const result = await auth.client.auth.exchangeCodeForSession(code);
    if (result.error?.status === 429) return authThrottled(request, 60);
    if (!result.error) {
      if ((await verifySession(auth.client)).status === "valid") return redirect(next);
      auth.clearSession();
    }
  } catch {
    // Use a generic error to keep provider details and callback parameters private.
  }
  return redirect(signInPath(next, "callback"));
}
