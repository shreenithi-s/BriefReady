import { NextRequest, NextResponse } from "next/server";
import { matchingAccount, privateError, requestAuth, sameOriginWrite, verifySession } from "@/lib/auth/server";

export async function POST(request: NextRequest) {
  if (!sameOriginWrite(request)) return privateError(403, "invalid_origin", "This request must come from BriefReady.");
  const auth = requestAuth(request);
  const result = await verifySession(auth.client);
  if (result.status === "valid" && !matchingAccount(request, result.session)) {
    return auth.finish(privateError(409, "account_changed", "The active account changed."));
  }
  try {
    await auth.client?.auth.signOut({ scope: "local" });
  } catch {
    // The local session still ends if Supabase cannot revoke it.
  }
  auth.clearSession();
  auth.setCookie("briefready-return", "", { maxAge: 0 });
  return auth.finish(new NextResponse(null, { status: 204 }));
}
