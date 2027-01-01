import { NextRequest, NextResponse } from "next/server";
import { returnPath, signUpPath } from "@/lib/auth/paths";
import { authThrottled, limitPublicAuth, readAuthForm, requestTooLarge } from "@/lib/request-protection";
import {
  createDemoSignupClient, privateError, requestAuth, sameOriginWrite, verifySession,
} from "@/lib/auth/server";

export async function POST(request: NextRequest) {
  const signup = createDemoSignupClient();
  if (!signup) return privateError(404, "registration_unavailable", "Demo registration is unavailable.");
  if (!sameOriginWrite(request)) return privateError(403, "invalid_origin", "This request must come from BriefReady.");
  const throttled = limitPublicAuth(request);
  if (throttled) return throttled;
  const auth = requestAuth(request);
  const next = returnPath(request.nextUrl.searchParams.get("next"));
  const redirect = (location: string) => auth.finish(new NextResponse(null, {
    status: 303, headers: { Location: location },
  }));
  const failed = () => redirect(signUpPath(next, true));
  if (!auth.client || request.headers.get("content-type")?.split(";")[0].trim().toLowerCase()
    !== "application/x-www-form-urlencoded") return failed();

  const form = await readAuthForm(request);
  if (form === null) return requestTooLarge();
  const email = form.get("email");
  const password = form.get("password");
  if (typeof email !== "string" || !email.trim() || email.length > 254
    || typeof password !== "string" || password.length < 12 || Buffer.byteLength(password, "utf8") > 72) return failed();

  try {
    const { data, error } = await signup.auth.signUp({ email: email.trim(), password });
    if (error?.status === 429) return authThrottled(request, 60);
    if (error || !data.session) return failed();
    const { access_token, refresh_token } = data.session;
    const adopted = await auth.client.auth.setSession({ access_token, refresh_token });
    if (!adopted.error && adopted.data.session && (await verifySession(auth.client)).status === "valid") {
      return redirect(next);
    }
  } catch {
    // Keep provider details and credentials out of application errors and logs.
  }
  auth.clearSession();
  return failed();
}
