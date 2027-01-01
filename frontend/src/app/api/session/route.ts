import { NextRequest, NextResponse } from "next/server";
import { matchingAccount, privateError, requestAuth, verifySession } from "@/lib/auth/server";

export async function GET(request: NextRequest) {
  const auth = requestAuth(request);
  const result = await verifySession(auth.client);
  if (result.status === "unavailable") {
    return auth.finish(privateError(503, "session_unavailable", "Sign-in is temporarily unavailable."));
  }
  if (result.status !== "valid") {
    return auth.finish(privateError(401, "session_expired", "Sign in again to continue."));
  }
  if (!matchingAccount(request, result.session)) {
    return auth.finish(privateError(409, "account_changed", "The active account changed."));
  }
  return auth.finish(new NextResponse(null, { status: 204 }));
}
