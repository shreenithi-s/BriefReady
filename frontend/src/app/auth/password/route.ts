import { NextRequest, NextResponse } from "next/server";
import { returnPath, signInPath } from "@/lib/auth/paths";
import { authThrottled, limitPublicAuth, readAuthForm, requestTooLarge } from "@/lib/request-protection";
import {
  emailPasswordEnabled, privateError, requestAuth, sameOriginWrite, verifySession,
} from "@/lib/auth/server";

export async function POST(request: NextRequest) {
  if (!sameOriginWrite(request)) return privateError(403, "invalid_origin", "This request must come from BriefReady.");
  const throttled = limitPublicAuth(request);
  if (throttled) return throttled;
  const auth = requestAuth(request);
  const next = returnPath(request.nextUrl.searchParams.get("next"));
  const redirect = (location: string) => auth.finish(new NextResponse(null, {
    status: 303, headers: { Location: location },
  }));
  const invalid = () => redirect(signInPath(next, "invalid"));
  const unavailable = () => redirect(signInPath(next, "unavailable"));
  if (!emailPasswordEnabled() || !auth.client) return unavailable();
  if (request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/x-www-form-urlencoded") {
    return invalid();
  }

  const form = await readAuthForm(request);
  if (form === null) return requestTooLarge();
  const email = form.get("email");
  const password = form.get("password");
  if (typeof email !== "string" || !email.trim() || email.length > 254
    || typeof password !== "string" || !password || password.length > 1024) return invalid();

  try {
    const { data, error } = await auth.client.auth.signInWithPassword({ email: email.trim(), password });
    if (error?.status === 429) return authThrottled(request, 60);
    if (error) return (error.status ?? 0) >= 500 ? unavailable() : invalid();
    if (data.session && (await verifySession(auth.client)).status === "valid") return redirect(next);
  } catch {
    // Do not include credentials or provider error details in responses or logs.
  }
  auth.clearSession();
  return unavailable();
}
