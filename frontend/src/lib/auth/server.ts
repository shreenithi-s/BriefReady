import "server-only";

import { createHash } from "node:crypto";
import { createServerClient, type CookieMethodsServer, type CookieOptions } from "@supabase/ssr";
import { createClient as createSupabaseClient } from "@supabase/supabase-js";
import { cookies } from "next/headers";
import { NextRequest, NextResponse } from "next/server";
import { workspaceHeader } from "./paths";

export function appOrigin(): string | null {
  try {
    const value = process.env.BRIEFREADY_APP_ORIGIN
      ?? (process.env.NODE_ENV === "development" ? "http://localhost:3000" : "");
    const url = new URL(value);
    const local = process.env.NODE_ENV === "development"
      && ["localhost", "127.0.0.1"].includes(url.hostname);
    return url.origin === value && (url.protocol === "https:" || (local && url.protocol === "http:"))
      ? url.origin
      : null;
  } catch {
    return null;
  }
}

function authConfig() {
  const origin = appOrigin();
  const key = process.env.SUPABASE_PUBLISHABLE_KEY;
  try {
    const url = new URL(process.env.SUPABASE_URL ?? "");
    const local = process.env.NODE_ENV === "development"
      && ["localhost", "127.0.0.1"].includes(url.hostname);
    if (!origin || !key?.startsWith("sb_publishable_") || url.href !== `${url.origin}/`
      || (url.protocol !== "https:" && !(local && url.protocol === "http:"))) return null;
    return { origin, url: url.origin, key };
  } catch {
    return null;
  }
}

export function googleEnabled() {
  return authConfig() !== null && process.env.SUPABASE_GOOGLE_ENABLED === "true";
}

export function emailPasswordEnabled() {
  return authConfig() !== null && process.env.SUPABASE_EMAIL_PASSWORD_ENABLED === "true";
}

export function demoSignupEnabled() {
  const origin = appOrigin();
  return process.env.NODE_ENV === "development"
    && origin !== null && ["localhost", "127.0.0.1"].includes(new URL(origin).hostname)
    && emailPasswordEnabled() && process.env.SUPABASE_DEMO_SIGNUP_ENABLED === "true";
}

function authFetch(input: RequestInfo | URL, init?: RequestInit) {
  const deadline = AbortSignal.timeout(8000);
  const signal = init?.signal ? AbortSignal.any([init.signal, deadline]) : deadline;
  return fetch(input, { ...init, signal, cache: "no-store", redirect: "error" });
}

export function createDemoSignupClient() {
  const config = authConfig();
  if (!config || !demoSignupEnabled()) return null;
  // Auto-confirmed signup returns tokens directly. Keep this SDK instance
  // server-side and let the existing SSR client handle the session cookies.
  return createSupabaseClient(config.url, config.key, {
    auth: { flowType: "implicit", persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
    global: { fetch: authFetch },
  });
}

function sessionCookieName() {
  return appOrigin()?.startsWith("https:") ? "__Host-briefready-auth" : "briefready-auth";
}

export function cookieOptions(): CookieOptions {
  return { httpOnly: true, secure: appOrigin()?.startsWith("https:") ?? true, sameSite: "lax", path: "/" };
}

function createClient(cookieMethods: CookieMethodsServer) {
  const config = authConfig();
  if (!config) return null;
  return createServerClient(config.url, config.key, {
    auth: { flowType: "pkce" },
    cookieOptions: { ...cookieOptions(), name: sessionCookieName() },
    cookies: cookieMethods,
    global: { fetch: authFetch },
  });
}

type AuthClient = ReturnType<typeof createClient>;
type VerifiedSession = { account: string; accessToken: string };
type SessionResult = { status: "valid"; session: VerifiedSession } | { status: "absent" | "unavailable" };

export async function verifySession(client: AuthClient): Promise<SessionResult> {
  if (!client) return { status: "absent" };
  try {
    // getSession may refresh and persist cookies. Verify the exact token that
    // will be sent to FastAPI, and never use cookie-backed session.user.
    const { data, error } = await client.auth.getSession();
    if (error) return { status: error.status && error.status >= 500 ? "unavailable" : "absent" };
    const accessToken = data.session?.access_token;
    if (!accessToken) return { status: "absent" };
    const result = await client.auth.getClaims(accessToken);
    if (result.error) {
      return { status: result.error.status && result.error.status >= 500 ? "unavailable" : "absent" };
    }
    const claims = result.data?.claims;
    const algorithm = result.data?.header.alg;
    if (!claims || (algorithm !== "ES256" && algorithm !== "RS256")
      || claims.iss !== `${authConfig()?.url}/auth/v1` || claims.role !== "authenticated"
      || (claims.is_anonymous ?? false) !== false || typeof claims.sub !== "string" || !claims.sub.trim()
      || typeof claims.session_id !== "string" || !claims.session_id.trim()
      || ![claims.aud].flat().includes("authenticated")) {
      return { status: "absent" };
    }
    return {
      status: "valid",
      session: {
        account: createHash("sha256").update(JSON.stringify([claims.iss, claims.sub, claims.session_id])).digest("hex"),
        accessToken,
      },
    };
  } catch {
    return { status: "unavailable" };
  }
}

export async function readPageSession() {
  const jar = await cookies();
  return verifySession(createClient({ getAll: () => jar.getAll(), setAll: () => {} }));
}

export function requestAuth(request: NextRequest) {
  const jar = new Map(request.cookies.getAll().map(({ name, value }) => [name, value]));
  const pending = new Map<string, { value: string; options: CookieOptions }>();
  function setCookie(name: string, value: string, options: CookieOptions) {
    const attributes = { ...options, ...cookieOptions() };
    if (attributes.maxAge && attributes.maxAge > 0) {
      const limit = name.endsWith("-code-verifier") ? 600 : 7 * 24 * 60 * 60;
      attributes.maxAge = Math.min(attributes.maxAge, limit);
    }
    if (attributes.maxAge === 0) jar.delete(name);
    else jar.set(name, value);
    pending.set(name, { value, options: attributes });
  }
  const client = createClient({
    getAll: () => Array.from(jar, ([name, value]) => ({ name, value })),
    setAll: (changes) => {
      for (const { name, value, options } of changes) setCookie(name, value, options);
    },
  });
  return {
    client,
    setCookie,
    clearSession() {
      const name = sessionCookieName();
      for (const key of new Set([...jar.keys(), ...pending.keys()])) {
        if (key === name || key.startsWith(`${name}.`) || key.startsWith(`${name}-code-verifier`)) {
          setCookie(key, "", { maxAge: 0 });
        }
      }
    },
    forwardedHeaders() {
      for (const [name, { value, options }] of pending) {
        if (options.maxAge === 0) request.cookies.delete(name);
        else request.cookies.set(name, value);
      }
      return new Headers(request.headers);
    },
    finish(response: NextResponse) {
      for (const [name, { value, options }] of pending) response.cookies.set(name, value, options);
      response.headers.set("Cache-Control", "private, no-store");
      response.headers.set("Referrer-Policy", "no-referrer");
      return response;
    },
  };
}

export function sameOriginWrite(request: NextRequest) {
  const origin = appOrigin();
  return origin !== null && request.headers.get("origin") === origin
    && !["cross-site", "same-site"].includes(request.headers.get("sec-fetch-site") ?? "");
}

export function matchingAccount(request: NextRequest, session: VerifiedSession) {
  return request.headers.get(workspaceHeader) === session.account;
}

export function privateError(status: number, code: string, message: string) {
  return NextResponse.json({ detail: { code, message } }, {
    status, headers: { "Cache-Control": "private, no-store" },
  });
}
