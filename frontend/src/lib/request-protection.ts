import "server-only";

import { timingSafeEqual } from "node:crypto";
import { isIP } from "node:net";
import { NextRequest, NextResponse } from "next/server";
import { privateError } from "@/lib/auth/server";

export function positiveLimit(value: string | undefined, fallback: number, maximum: number) {
  const parsed = value === undefined ? fallback : Number(value);
  if (!Number.isSafeInteger(parsed) || parsed < 1 || parsed > maximum) {
    throw new Error("Invalid request protection configuration");
  }
  return parsed;
}

export async function boundedBody(request: NextRequest, maximum: number): Promise<Uint8Array<ArrayBuffer> | null> {
  const length = request.headers.get("content-length");
  if (length && /^\d+$/.test(length) && Number(length) > maximum) return null;
  if (!request.body) return new Uint8Array();

  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > maximum) {
        void reader.cancel().catch(() => {});
        return null;
      }
      if (value.byteLength) chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const buffer = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    buffer.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return buffer;
}

export function requestTooLarge() {
  return privateError(413, "request_too_large", "This request exceeds the size limit.");
}

export async function readAuthForm(request: NextRequest) {
  const maximum = positiveLimit(process.env.BRIEFREADY_AUTH_BODY_BYTES, 16384, 65536);
  try {
    const bytes = await boundedBody(request, maximum);
    return bytes === null ? null : new URLSearchParams(new TextDecoder().decode(bytes));
  } catch {
    return new URLSearchParams();
  }
}

function trustedClient(request: NextRequest): string {
  const secret = process.env.BRIEFREADY_AUTH_INGRESS_SECRET;
  const proof = request.headers.get("x-briefready-ingress");
  if (!secret || secret.length < 32 || !proof || !timingEqual(secret, proof)) return "unattributed";
  const address = request.headers.get("x-briefready-client-ip") ?? "";
  const version = isIP(address);
  if (version === 4) return address;
  if (version !== 6 || address.includes("%")) return "unattributed";

  const normalized = new URL(`http://[${address}]/`).hostname.slice(1, -1);
  const mapped = /^::ffff:([a-f0-9]+):([a-f0-9]+)$/.exec(normalized);
  if (mapped) return mapped.slice(1).map((part) => {
    const word = Number.parseInt(part, 16);
    return `${word >> 8}.${word & 255}`;
  }).join(".");
  const [first, last] = normalized.split("::");
  const leading = first ? first.split(":") : [];
  const trailing = last ? last.split(":") : [];
  return [...leading, ...Array(8 - leading.length - trailing.length).fill("0"), ...trailing].slice(0, 4).join(":");
}

function timingEqual(first: string, second: string) {
  const expected = Buffer.from(first);
  const supplied = Buffer.from(second);
  return expected.length === supplied.length && timingSafeEqual(expected, supplied);
}

const processState = globalThis as typeof globalThis & {
  briefReadyAuthTraffic?: { start: number; total: number; clients: Map<string, number> };
};
const authTraffic = processState.briefReadyAuthTraffic ??= { start: 0, total: 0, clients: new Map() };
const WINDOW_MS = 60000;

export function authThrottled(request: NextRequest, seconds: number) {
  const headers = { "Retry-After": String(seconds), "Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer" };
  const message = `Too many authentication attempts. Try again in ${seconds} seconds.`;
  if (request.headers.get("accept")?.includes("text/html")) {
    return new NextResponse(
      `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
      <title>Try again | BriefReady</title>
      <body style="margin:0;background:#111310;color:#f1f0e9;font:1rem system-ui">
      <main style="max-width:30rem;margin:12vh auto;padding:2rem">
      <h1 style="color:#c8d8a0">Try again shortly</h1><p>${message}</p>
      <a href="/sign-in" style="color:#c8d8a0">Back to sign-in</a></main></body></html>`,
      { status: 429, headers: { ...headers, "Content-Type": "text/html; charset=utf-8" } },
    );
  }
  return NextResponse.json({ detail: { code: "rate_limited", message } }, { status: 429, headers });
}

export function limitPublicAuth(request: NextRequest) {
  const totalLimit = positiveLimit(process.env.BRIEFREADY_AUTH_GLOBAL_PER_MINUTE, 90, 10000);
  const clientLimit = positiveLimit(process.env.BRIEFREADY_AUTH_IP_PER_MINUTE, 30, 1000);
  const now = performance.now();
  if (now >= authTraffic.start + WINDOW_MS) {
    authTraffic.start = now;
    authTraffic.total = 0;
    authTraffic.clients.clear();
  }
  const client = trustedClient(request);
  const count = authTraffic.clients.get(client) ?? 0;
  if (authTraffic.total >= totalLimit || count >= clientLimit) {
    return authThrottled(request, Math.max(1, Math.ceil((authTraffic.start + WINDOW_MS - now) / 1000)));
  }
  authTraffic.total++;
  authTraffic.clients.set(client, count + 1);
}
