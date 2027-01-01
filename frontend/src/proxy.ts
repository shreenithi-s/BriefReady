import { NextRequest, NextResponse } from "next/server";
import { signInPath } from "@/lib/auth/paths";
import { appOrigin, requestAuth, verifySession } from "@/lib/auth/server";

export async function proxy(request: NextRequest) {
  const auth = requestAuth(request);
  const result = await verifySession(auth.client);
  if (result.status !== "valid") {
    const destination = signInPath(request.nextUrl.pathname,
      result.status === "unavailable" ? "unavailable" : undefined);
    return auth.finish(NextResponse.redirect(new URL(destination, appOrigin() ?? request.url)));
  }
  return auth.finish(NextResponse.next({ request: { headers: auth.forwardedHeaders() } }));
}

export const config = { matcher: ["/projects/:path*"] };
