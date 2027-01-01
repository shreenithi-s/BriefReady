import assert from "node:assert/strict";
import { execFile, spawn } from "node:child_process";
import { createHash, generateKeyPairSync, randomUUID, sign } from "node:crypto";
import { existsSync } from "node:fs";
import { cp, mkdir, mkdtemp, readFile, realpath, rm } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { parseEnv } from "node:util";
import { test } from "node:test";

const ALICE = "10000000-0000-4000-8000-000000000001";
const BOB = "10000000-0000-4000-8000-000000000002";
const ALICE_PROJECT = "20000000-0000-4000-8000-000000000001";
const BOB_PROJECT = "20000000-0000-4000-8000-000000000002";
const HEADER = "x-briefready-account";
const workspace = fileURLToPath(new URL("../", import.meta.url));
const revision = "0".repeat(64);
const sessionId = (sub) => sub.replace(/^1/, "3");
const demoCredentials = {
  [ALICE]: { email: "alice@briefready.example", password: "alice-fixture-password" },
  [BOB]: { email: "bob@briefready.example", password: "bob-fixture-password" },
};

async function listen(server) {
  await new Promise((resolve, reject) => server.once("error", reject).listen(0, "127.0.0.1", resolve));
  return `http://127.0.0.1:${server.address().port}`;
}

async function waitFor(check, message, duration = 45000) {
  const end = Date.now() + duration;
  while (Date.now() < end) {
    const value = await check();
    if (value) return value;
    await delay(100);
  }
  assert.fail(message);
}

async function removeFixture(directory, parent) {
  const resolved = await realpath(directory);
  assert.equal(dirname(resolved), await realpath(parent));
  await rm(resolved, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
}

async function stop(processHandle) {
  if (processHandle.exitCode !== null) return;
  if (process.platform === "win32") {
    await new Promise((resolve) => execFile("taskkill", ["/PID", String(processHandle.pid), "/T", "/F"],
      { windowsHide: true }, (error) => {
        if (error && processHandle.exitCode === null) processHandle.kill();
        resolve();
      }));
  } else {
    await new Promise((resolve) => {
      processHandle.once("exit", resolve);
      processHandle.kill();
    });
  }
}

function json(response, payload, status = 200) {
  response.writeHead(status, { "Content-Type": "application/json" });
  response.end(JSON.stringify(payload));
}

function savedBrief(project) {
  return {
    project_id: project.id, status: "draft", current_source_revision: revision, edit_revision: revision, legacy_text: null,
    brief: {
      source_revision: revision, edit_revision: revision, generated_as: "draft",
      generated_at: project.created_at, updated_at: project.updated_at,
      narrative: { overview_notes: null, objective_notes: null, provenance: "user_authored" },
      snapshot: {
        title: project.title, original_request: project.original_request, project_type: "Archive", domain: "Research",
        analysis_overview: "A private collection.", objectives: [], requirements: {
          confirmed: [], unclear: [], missing: [], conflicting: [], pending_review: [],
        },
        domain_uncertainties: [], outstanding_questions: [], deliverables: [], constraints: [],
        budget: [], timeline: [], definition_of_done: [], acceptance_criteria: [],
        readiness: {
          score: null, scoring_version: "fixture", earned_weight: 0, possible_weight: 0, status: "needs_clarification",
          analysis_current: true, pending_response_ids: [], blocker_reasons: [],
        },
        confirmation_state: "not_confirmed", confirmed_scope: null, blueprint_summary: null, clarification_responses: [],
      },
    },
  };
}

async function body(request) {
  const chunks = [];
  for await (const chunk of request) chunks.push(chunk);
  return chunks.length ? JSON.parse(Buffer.concat(chunks).toString()) : null;
}

async function providers() {
  const { privateKey, publicKey } = generateKeyPairSync("ec", { namedCurve: "prime256v1" });
  const key = { ...publicKey.export({ format: "jwk" }), alg: "ES256", use: "sig", kid: "fixture" };
  const codeChallenges = new Map();
  const refreshTokens = new Map();
  const projects = new Map([ALICE, BOB].map((user, index) => [user, {
    id: index ? BOB_PROJECT : ALICE_PROJECT, title: index ? "Bob’s private brief" : "Alice’s private brief",
    original_request: index ? "Bob’s project description." : "Alice’s project description.",
    status: "draft", analysis: null, readiness_score: null, blueprint: null, brief: null,
    created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z",
  }]));
  const state = {
    user: ALICE, expire: false, rejectRefresh: false, refreshes: 0, forwarded: [],
    passwordAttempts: 0, anonymousPasswordSession: false, registrations: 0, confirmationPending: false,
    throttleAnalysis: false,
  };
  const registered = new Set(Object.values(demoCredentials).map(({ email }) => email));
  let frontend;
  let issuer;

  function session(sub, anonymous = false) {
    const user = { id: sub, aud: "authenticated", role: "authenticated" };
    const now = Math.floor(Date.now() / 1000);
    const base64 = (value) => Buffer.from(JSON.stringify(value)).toString("base64url");
    const lifetime = state.expire ? -5 : 3600;
    state.expire = false;
    const claims = {
      sub, aud: "authenticated", role: "authenticated", iss: issuer,
      session_id: sessionId(sub), exp: now + lifetime, iat: now, is_anonymous: anonymous,
    };
    const unsigned = `${base64({ alg: "ES256", kid: key.kid, typ: "JWT" })}.${base64(claims)}`;
    const signature = sign("sha256", Buffer.from(unsigned), { key: privateKey, dsaEncoding: "ieee-p1363" });
    const refresh = randomUUID();
    refreshTokens.set(refresh, sub);
    return {
      user, token_type: "bearer", expires_in: lifetime, expires_at: now + lifetime,
      access_token: `${unsigned}.${signature.toString("base64url")}`, refresh_token: refresh,
    };
  }

  const server = createServer(async (request, response) => {
    const url = new URL(request.url, "http://127.0.0.1");
    try {
      if (url.pathname === "/auth/v1/authorize") {
        const code = randomUUID();
        const callback = new URL(url.searchParams.get("redirect_to"));
        assert.equal(callback.href, `${frontend}/auth/callback`);
        assert.equal(url.searchParams.get("provider"), "google");
        assert.equal(url.searchParams.get("code_challenge_method"), "s256");
        const challenge = url.searchParams.get("code_challenge");
        assert.ok(challenge);
        codeChallenges.set(code, { challenge, user: state.user });
        callback.searchParams.set("code", code);
        response.writeHead(302, { Location: callback.href }).end();
        return;
      }
      if (url.pathname === "/auth/v1/token") {
        const payload = await body(request);
        if (url.searchParams.get("grant_type") === "password") {
          state.passwordAttempts++;
          const sub = Object.keys(demoCredentials).find((id) => {
            const account = demoCredentials[id];
            return account.email === payload.email && account.password === payload.password;
          });
          if (!sub) return json(response, { message: "fixture-provider-detail", code: "invalid_credentials" }, 400);
          return json(response, session(sub, state.anonymousPasswordSession));
        }
        if (url.searchParams.get("grant_type") === "pkce") {
          const exchange = codeChallenges.get(payload.auth_code);
          codeChallenges.delete(payload.auth_code);
          if (!exchange || createHash("sha256").update(payload.code_verifier).digest("base64url") !== exchange.challenge) {
            return json(response, { message: "Invalid test callback", code: "bad_code_verifier" }, 400);
          }
          return json(response, session(exchange.user));
        }
        state.refreshes++;
        const sub = refreshTokens.get(payload.refresh_token);
        if (!sub || state.rejectRefresh) {
          return json(response, { message: "Test refresh expired", code: "refresh_token_not_found" }, 400);
        }
        refreshTokens.delete(payload.refresh_token);
        return json(response, session(sub));
      }
      if (url.pathname === "/auth/v1/signup") {
        state.registrations++;
        const payload = await body(request);
        assert.ok(!payload.code_challenge);
        if (registered.has(payload.email)) return json(response, { message: "User already registered", code: "user_already_exists" }, 422);
        if (state.confirmationPending) return json(response, { id: BOB, email: payload.email });
        registered.add(payload.email);
        return json(response, session(ALICE));
      }
      if (url.pathname === "/auth/v1/.well-known/jwks.json") return json(response, { keys: [key] });
      if (url.pathname === "/auth/v1/logout") {
        response.writeHead(204).end();
        return;
      }
      const match = /^Bearer ([^.]+)\.([^.]+)\./.exec(request.headers.authorization ?? "");
      if (!match) return json(response, { detail: "Bearer required" }, 401);
      const { sub } = JSON.parse(Buffer.from(match[2], "base64url"));
      if (url.pathname === "/auth/v1/user") return json(response, { id: sub, aud: "authenticated", role: "authenticated" });
      const project = projects.get(sub);
      const payload = await body(request);
      state.forwarded.push({ method: request.method, url, sub, payload, cookie: request.headers.cookie });
      const id = url.pathname.split("/")[3];
      if (id && id !== project.id) return json(response, { detail: "Project not found" }, 404);
      if (url.pathname === "/api/projects" && request.method === "GET") return json(response, [project]);
      if (url.pathname === "/api/projects" && request.method === "POST") return json(response, { ...project, ...payload }, 201);
      if (url.pathname.endsWith("/analyze") && state.throttleAnalysis) {
        response.setHeader("Retry-After", "70");
        return json(response, { detail: { code: "rate_limited", message: "AI is temporarily busy." } }, 429);
      }
      if (url.pathname.endsWith("/brief/pdf")) {
        if (url.searchParams.get("expected_edit_revision") !== revision) {
          return json(response, { detail: { code: "edit_revision_conflict", message: "Reopen the brief." } }, 409);
        }
        response.writeHead(200, {
          "Content-Type": "application/pdf", "Content-Disposition": 'attachment; filename="briefready-private.pdf"',
        }).end("%PDF-1.4\nmock attachment");
        return;
      }
      if (request.method === "PATCH") {
        return json(response, { detail: { code: "edit_revision_conflict", message: "Reopen the brief." } }, 409);
      }
      if (url.pathname.endsWith("/brief")) return json(response, savedBrief(project));
      return json(response, project);
    } catch {
      json(response, { detail: "Test provider error" }, 500);
    }
  });
  const origin = await listen(server);
  issuer = origin + "/auth/v1";
  return {
    origin, state, server,
    setFrontend(value) { frontend = value; },
    account(sub) { return createHash("sha256").update(JSON.stringify([issuer, sub, sessionId(sub)])).digest("hex"); },
  };
}

class BrowserCookies {
  values = new Map();

  async fetch(url, init = {}) {
    const headers = new Headers(init.headers);
    headers.set("cookie", Array.from(this.values, ([key, value]) => `${key}=${value}`).join("; "));
    const response = await fetch(url, { ...init, headers, redirect: "manual" });
    for (const cookie of response.headers.getSetCookie()) {
      const [pair] = cookie.split(";");
      const separator = pair.indexOf("=");
      const name = pair.slice(0, separator);
      if (/;\s*Max-Age=0\b/i.test(cookie)) this.values.delete(name);
      else this.values.set(name, pair.slice(separator + 1));
    }
    return response;
  }
}

async function startApp(t, fixture, mode = "google", liveSettings, testOverrides) {
  const parent = join(workspace, ".next");
  await mkdir(parent, { recursive: true });
  const directory = await mkdtemp(join(parent, "briefready-auth-test-"));
  const portProbe = createServer();
  if (liveSettings) {
    await new Promise((resolve, reject) => portProbe.once("error", reject)
      .listen(Number(new URL(liveSettings.BRIEFREADY_APP_ORIGIN).port), "127.0.0.1", resolve));
  }
  const origin = liveSettings?.BRIEFREADY_APP_ORIGIN ?? await listen(portProbe);
  if (portProbe.listening) await new Promise((resolve) => portProbe.close(resolve));
  fixture.setFrontend(origin);
  await Promise.all(["src", "public", "package.json", "tsconfig.json", "next.config.ts"].map((entry) =>
    cp(join(workspace, entry), join(directory, entry), { recursive: true })));
  const server = spawn(process.execPath, [
    join(workspace, "node_modules/next/dist/bin/next"), "dev", "--hostname", "127.0.0.1", "--port", new URL(origin).port,
  ], {
    cwd: directory, windowsHide: true,
    env: {
      ...process.env, NEXT_TELEMETRY_DISABLED: "1",
      BRIEFREADY_APP_ORIGIN: origin, BRIEFREADY_API_BASE_URL: fixture.origin,
      SUPABASE_URL: fixture.origin, SUPABASE_PUBLISHABLE_KEY: "sb_publishable_fixture_only",
      SUPABASE_GOOGLE_ENABLED: String(mode === "google"),
      SUPABASE_EMAIL_PASSWORD_ENABLED: String(mode !== "google"),
      SUPABASE_DEMO_SIGNUP_ENABLED: String(mode === "signup"),
      ...liveSettings,
      ...testOverrides,
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  let output = "";
  for (const stream of [server.stdout, server.stderr]) stream.on("data", (chunk) => { output += chunk; });
  t.after(async () => {
    await stop(server);
    server.stdout.destroy();
    server.stderr.destroy();
    await removeFixture(directory, parent);
  });
  await waitFor(async () => {
    if (server.exitCode !== null) {
      assert.fail(liveSettings ? "The isolated Next.js verification server exited early."
        : `The isolated Next.js test server exited early.\n${output}`);
    }
    const response = await fetch(origin).catch(() => null);
    return response?.status === 200;
  }, "Next.js test server failed to start");
  return { origin, output: () => output };
}

async function login(fixture, origin, browser, sub, next = "/projects") {
  fixture.state.user = sub;
  const start = await browser.fetch(`${origin}/auth/google?${new URLSearchParams({ next })}`, {
    method: "POST", headers: { Origin: origin },
  });
  assert.equal(start.status, 303);
  assert.equal(start.headers.get("Cache-Control"), "private, no-store");
  const verifier = start.headers.getSetCookie().find((entry) => entry.startsWith("briefready-auth-code-verifier="));
  assert.ok(verifier?.includes("HttpOnly") && /SameSite=lax/i.test(verifier));
  const provider = await browser.fetch(start.headers.get("Location"));
  assert.equal(provider.status, 302);
  const callback = await browser.fetch(provider.headers.get("Location"));
  assert.equal(callback.status, 303);
  assert.ok(callback.headers.getSetCookie().some((cookie) => cookie.startsWith("briefready-auth=") && cookie.includes("HttpOnly")));
  return callback.headers.get("Location");
}

async function connect(url) {
  const socket = new WebSocket(url);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });
  let sequence = 0;
  const pending = new Map();
  socket.addEventListener("message", ({ data }) => {
    const { id, result, error } = JSON.parse(data);
    const entry = pending.get(id);
    if (entry) {
      pending.delete(id);
      if (error) entry.reject(new Error(error.message));
      else entry.resolve(result);
    }
  });
  socket.addEventListener("close", () => {
    for (const entry of pending.values()) entry.reject(new Error(`Browser closed during ${entry.method}`));
    pending.clear();
  });
  return {
    close: () => socket.close(),
    send(method, params = {}) {
      return new Promise((resolve, reject) => {
        const id = ++sequence;
        pending.set(id, { method, resolve, reject });
        socket.send(JSON.stringify({ id, method, params }));
      });
    },
    async evaluate(expression) {
      try {
        const reply = await this.send("Runtime.evaluate", { expression, returnByValue: true });
        return reply.result?.value;
      } catch (error) {
        if (/context|navigation/i.test(error.message)) return undefined;
        throw error;
      }
    },
  };
}

async function browserChecks(t, executable, fixture, origin, mode = "google", live) {
  const directory = await mkdtemp(join(tmpdir(), "briefready-chrome-"));
  const downloads = join(directory, "downloads");
  await mkdir(downloads);
  const process = spawn(executable, [
    "--headless=new", "--disable-gpu", "--disable-background-networking", "--disable-component-update", "--disable-sync",
    "--disable-extensions", "--no-first-run", "--no-default-browser-check",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
    "--remote-debugging-port=0", `--user-data-dir=${join(directory, "profile")}`, "about:blank",
  ], { windowsHide: true, stdio: ["ignore", "ignore", "pipe"] });
  let diagnostics = "";
  process.stderr.on("data", (chunk) => { diagnostics += chunk; });
  t.after(async () => {
    await stop(process);
    await removeFixture(directory, tmpdir());
  });
  const devtools = await waitFor(
    () => readFile(join(directory, "profile", "DevToolsActivePort"), "utf8").catch(() => null),
    "Chrome did not start",
  );
  const [port, browserPath] = devtools.trim().split(/\r?\n/);
  const endpoint = `http://127.0.0.1:${port}`;
  const browser = await connect(`ws://127.0.0.1:${port}${browserPath}`);
  t.after(() => browser.close());
  await browser.send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: downloads });

  async function tab() {
    const info = await (await fetch(`${endpoint}/json/new?about:blank`, { method: "PUT" })).json();
    const page = await connect(info.webSocketDebuggerUrl);
    await page.send("Page.enable");
    return page;
  }
  async function textOn(page, value) {
    await waitFor(() => page.evaluate(`document.body?.innerText.includes(${JSON.stringify(value)})`),
      `Chrome did not display: ${value}`);
  }
  async function size(page, width) {
    await page.send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: false });
    await waitFor(() => page.evaluate(`innerWidth === ${width} && document.documentElement.scrollWidth <= ${width}`),
      `Horizontal overflow at ${width}px`);
  }
  const signInText = mode === "password" ? "Email address" : "Continue with Google";
  async function signIn(page, sub) {
    if (mode === "password") {
      const { email, password } = (live?.credentials ?? demoCredentials)[sub];
      await page.evaluate(`
        document.querySelector('input[name=email]').value = ${JSON.stringify(email)};
        document.querySelector('input[name=password]').value = ${JSON.stringify(password)};
        document.querySelector('form button[type=submit]').click();
      `);
    } else {
      fixture.state.user = sub;
      await page.evaluate("document.querySelector('form button[type=submit]').click()");
    }
  }
  let alice;
  try {
    alice = await tab();
    await alice.send("Page.navigate", { url: origin });
    await textOn(alice, "Great work");
    assert.equal(await alice.evaluate("Boolean(document.querySelector('a[href^=\"/projects\"]'))"), false);
    await alice.evaluate("Array.from(document.querySelectorAll('a[href=\"/sign-in\"]')).find(link => link.textContent.includes('Get started') && link.offsetWidth).click()");
    await textOn(alice, signInText);
    assert.equal(await alice.evaluate("location.pathname"), "/sign-in");
    await alice.send("Page.navigate", { url: `${origin}/projects/${live?.aliceProject ?? ALICE_PROJECT}` });
    await textOn(alice, signInText);
    for (const width of [390, 768, 1440]) await size(alice, width);

    await signIn(alice, ALICE);
    await textOn(alice, "Alice’s private brief");
    for (const width of [390, 768, 1440]) await size(alice, width);
    assert.equal(await alice.evaluate("document.cookie.includes('briefready-auth')"), false);
    if (!live) {
      fixture.state.throttleAnalysis = true;
      try {
        await textOn(alice, "Analyze requirements");
        await alice.evaluate("Array.from(document.querySelectorAll('button')).find(button => button.textContent.includes('Analyze requirements')).click()");
        await textOn(alice, "AI usage is temporarily limited. Try again in 2 minutes.");
      } finally {
        fixture.state.throttleAnalysis = false;
      }
    }

    await textOn(alice, "Download PDF");
    const download = "Array.from(document.querySelectorAll('button')).find(button => button.textContent.includes('Download PDF'))";
    await waitFor(() => alice.evaluate(`Boolean(${download} && !${download}.disabled)`), "The PDF control did not become available");
    await alice.evaluate(`${download}.click()`);
    const attachment = await waitFor(
      () => readFile(join(downloads, live?.filename ?? "briefready-private.pdf"), "utf8").catch(() => null),
      "Chrome did not save the PDF attachment",
    );
    assert.match(attachment, /^%PDF-1\.4/);

    const bob = await tab();
    try {
      await bob.send("Page.navigate", { url: `${origin}/sign-in` });
      await textOn(bob, signInText);
      await signIn(bob, BOB);
      await textOn(bob, "Bob’s private brief");
      await alice.send("Page.bringToFront");
      await textOn(alice, "Bob’s private brief");
      assert.equal(await alice.evaluate("document.body.innerText.includes('Alice’s private brief')"), false);
      await alice.evaluate("Array.from(document.querySelectorAll('button')).find(button => button.offsetWidth && button.textContent === 'Sign out').click()");
      await textOn(alice, "Great work");
      assert.equal(await alice.evaluate("location.pathname"), "/");
      const signedOutDocument = await alice.evaluate("performance.timeOrigin");
      await alice.evaluate("history.back()");
      assert.equal(typeof signedOutDocument, "number");
      await waitFor(async () => {
        const currentDocument = await alice.evaluate("performance.timeOrigin");
        return typeof currentDocument === "number" &&
          currentDocument !== signedOutDocument;
      }, "Chrome did not navigate back after sign-out");
      await waitFor(() => alice.evaluate(
        "['/', '/sign-in'].includes(location.pathname) && document.readyState === 'complete' && !!document.body"
      ), "Back navigation did not return to a ready public page");
      assert.equal(await alice.evaluate("document.body.innerText.includes('Bob’s private brief')"), false);
      await alice.send("Page.navigate", { url: `${origin}/projects` });
      await textOn(alice, signInText);
    } finally {
      bob.close();
    }
  } catch (error) {
    if (diagnostics.includes("ERROR")) {
      t.diagnostic(diagnostics.split(/\r?\n/).filter((line) => line.includes("ERROR")).slice(-5).join("\n"));
    }
    throw error;
  } finally {
    alice?.close();
    await browser.send("Browser.close").catch(() => {});
    browser.close();
  }
}

const paths = [
  ["GET", ""], ["POST", ""], ["GET", "/:id"], ["POST", "/:id/analyze"], ["GET", "/:id/radar"],
  ["GET", "/:id/readiness"], ["GET", "/:id/clarifications"], ["GET", "/:id/responses"],
  ["POST", "/:id/responses"], ["POST", "/:id/reanalyze"], ["GET", "/:id/confirmation"],
  ["POST", "/:id/confirmation"], ["GET", "/:id/blueprint"], ["POST", "/:id/blueprint"],
  ["GET", "/:id/brief"], ["POST", "/:id/brief"], ["PATCH", "/:id/brief"], ["GET", "/:id/brief/pdf"],
];

test("server-managed frontend authentication against loopback Supabase and FastAPI fixtures", { timeout: 180000 }, async (t) => {
  const fixture = await providers();
  t.after(() => fixture.server.closeAllConnections());
  t.after(() => fixture.server.close());
  const { origin, output } = await startApp(t, fixture, "google", undefined, { BRIEFREADY_PROJECT_BODY_BYTES: "256" });
  const browser = new BrowserCookies();
  const aliceHeaders = { [HEADER]: fixture.account(ALICE) };
  const bobHeaders = { [HEADER]: fixture.account(BOB) };

  await t.test("public homepage, anonymous redirects, callback rejection and CSRF", async () => {
    const publicPage = await (await browser.fetch(origin)).text();
    assert.match(publicPage, /Great work/);
    assert.doesNotMatch(publicPage, /href="\/projects/);
    const redirect = await browser.fetch(`${origin}/projects/new`);
    assert.equal(redirect.status, 307);
    assert.equal(new URL(redirect.headers.get("Location"), origin).searchParams.get("next"), "/projects/new");
    assert.equal((await browser.fetch(`${origin}/api/projects`)).status, 401);
    const invalid = await browser.fetch(`${origin}/auth/callback?code=invalid-fixture&next=//example.invalid`);
    assert.equal(invalid.status, 303);
    assert.equal(invalid.headers.get("Location"), "/sign-in?next=%2Fprojects&reason=callback");
    const denied = await browser.fetch(`${origin}/auth/google`, { method: "POST", headers: { Origin: "https://example.invalid" } });
    assert.equal(denied.status, 403);
    const password = await browser.fetch(`${origin}/auth/password`, {
      method: "POST", headers: { Origin: origin }, body: new URLSearchParams(demoCredentials[ALICE]),
    });
    assert.equal(password.headers.get("Location"), "/sign-in?next=%2Fprojects&reason=unavailable");
    assert.equal(fixture.state.passwordAttempts, 0);
  });

  await t.test("PKCE login, local return paths and private workspace", async () => {
    assert.equal(await login(fixture, origin, browser, ALICE, "/projects/new"), "/projects/new");
    const page = await browser.fetch(`${origin}/projects/new`);
    assert.equal(page.status, 200);
    assert.match(page.headers.get("Cache-Control"), /no-store/);
    assert.match(await page.text(), /data-workspace-account=/);
    for (const invalid of ["//example.invalid", "/%2f%2fexample.invalid", "/projects\\example.invalid", "https://example.invalid"]) {
      assert.equal(await login(fixture, origin, browser, ALICE, invalid), "/projects");
    }
  });

  await t.test("all 18 operations, authoritative status, request bodies, no-store and PDF attachment", async () => {
    const before = fixture.state.forwarded.length;
    for (const [method, path] of paths) {
      const pdf = path.endsWith("/pdf");
      const suffix = path.replace(":id", ALICE_PROJECT) + (pdf
        ? `?expected_source_revision=${revision}&expected_edit_revision=${revision}&other=drop` : "");
      const headers = { ...aliceHeaders, Authorization: "Caller supplied credential", Origin: origin, "Content-Type": "application/json" };
      const payload = path.endsWith("/responses") ? { idempotency_key: "test-idempotency", form_revision: revision } : {};
      const response = await browser.fetch(`${origin}/api/projects${suffix}`, {
        method, headers, body: method === "GET" ? undefined : JSON.stringify(payload),
      });
      assert.equal(response.status, method === "PATCH" ? 409 : method === "POST" && path === "" ? 201 : 200, `${method} ${path}`);
      assert.equal(response.headers.get("Cache-Control"), "private, no-store");
      if (method === "PATCH") assert.equal((await response.json()).detail.code, "edit_revision_conflict");
      if (pdf) {
        assert.equal(response.headers.get("Content-Type"), "application/pdf");
        assert.equal(response.headers.get("Content-Disposition"), 'attachment; filename="briefready-private.pdf"');
        assert.match(await response.text(), /^%PDF-1\.4/);
      }
    }
    const operations = fixture.state.forwarded.slice(before);
    assert.equal(operations.length, 18);
    assert.ok(operations.every((entry) => entry.sub === ALICE && entry.cookie === undefined));
    assert.equal(operations.find((entry) => entry.payload?.idempotency_key)?.payload.idempotency_key, "test-idempotency");
    assert.equal(operations.at(-1).url.searchParams.has("other"), false);
    for (const path of ["/upstream", `/${ALICE_PROJECT}/collection`, `/${ALICE_PROJECT}/brief%2Fpdf`]) {
      assert.equal((await browser.fetch(`${origin}/api/projects${path}`, { headers: aliceHeaders })).status, 404);
    }
    const denied = await browser.fetch(`${origin}/api/projects/${ALICE_PROJECT}/analyze`, {
      method: "POST", headers: { ...aliceHeaders, Origin: "https://example.invalid" },
    });
    assert.equal(denied.status, 403);
    assert.equal(fixture.state.forwarded.length, before + 18);
    const oversized = await browser.fetch(`${origin}/api/projects`, {
      method: "POST",
      headers: { ...aliceHeaders, Origin: origin, "Content-Type": "application/json" },
      body: JSON.stringify({ title: "Oversized fixture", original_request: "x".repeat(257) }),
    });
    assert.equal(oversized.status, 413);
    assert.equal(fixture.state.forwarded.length, before + 18);
    fixture.state.throttleAnalysis = true;
    const throttled = await browser.fetch(`${origin}/api/projects/${ALICE_PROJECT}/analyze`, {
      method: "POST", headers: { ...aliceHeaders, Origin: origin },
    });
    assert.equal(throttled.status, 429);
    assert.equal(throttled.headers.get("Retry-After"), "70");
    fixture.state.throttleAnalysis = false;
  });

  await t.test("account switching blocks stale tabs and cross-owner reads; logout clears the session", async () => {
    await login(fixture, origin, browser, BOB);
    const before = fixture.state.forwarded.length;
    const stale = await browser.fetch(`${origin}/api/projects`, { headers: aliceHeaders });
    assert.equal(stale.status, 409);
    assert.equal((await stale.json()).detail.code, "account_changed");
    assert.equal(fixture.state.forwarded.length, before);
    assert.equal((await browser.fetch(`${origin}/api/projects/${ALICE_PROJECT}`, { headers: bobHeaders })).status, 404);
    const list = await (await browser.fetch(`${origin}/api/projects`, { headers: bobHeaders })).json();
    assert.deepEqual(list.map((project) => project.id), [BOB_PROJECT]);
    const logout = await browser.fetch(`${origin}/auth/logout`, { method: "POST", headers: { ...bobHeaders, Origin: origin } });
    assert.equal(logout.status, 204);
    assert.equal(browser.values.size, 0);
    assert.equal((await browser.fetch(`${origin}/api/projects`, { headers: bobHeaders })).status, 401);
  });

  await t.test("refresh is persisted and a failed refresh prevents writes", async () => {
    // The freshly exchanged access token is expired, so the callback itself must refresh it.
    fixture.state.expire = true;
    const previous = fixture.state.refreshes;
    await login(fixture, origin, browser, ALICE);
    assert.equal(fixture.state.refreshes, previous + 1);
    const original = browser.values.get("briefready-auth");
    assert.ok(original?.startsWith("base64-"));
    const cookie = JSON.parse(Buffer.from(original.slice(7), "base64url"));
    cookie.expires_at = 1;
    browser.values.set("briefready-auth", "base64-" + Buffer.from(JSON.stringify(cookie)).toString("base64url"));
    const refresh = await browser.fetch(`${origin}/projects/new`);
    assert.equal(refresh.status, 200);
    assert.match(await refresh.text(), /data-workspace-account=/);
    assert.equal(fixture.state.refreshes, previous + 2);
    assert.notEqual(browser.values.get("briefready-auth"), original);

    const expired = JSON.parse(Buffer.from(browser.values.get("briefready-auth").slice(7), "base64url"));
    expired.expires_at = 1;
    browser.values.set("briefready-auth", "base64-" + Buffer.from(JSON.stringify(expired)).toString("base64url"));
    fixture.state.rejectRefresh = true;
    const before = fixture.state.forwarded.length;
    const denied = await browser.fetch(`${origin}/api/projects`, {
      method: "POST", headers: { ...aliceHeaders, Origin: origin, "Content-Type": "application/json" }, body: "{}",
    });
    fixture.state.rejectRefresh = false;
    assert.equal(denied.status, 401);
    assert.equal(fixture.state.forwarded.length, before);
    assert.doesNotMatch(output(), /invalid-fixture|sb_publishable_fixture_only/);
  });

  const chrome = process.env.BRIEFREADY_TEST_CHROME
    ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
  await t.test("responsive Chrome workspace, account change and logout", { skip: !existsSync(chrome) }, async (browserTest) => {
    await browserChecks(browserTest, chrome, fixture, origin);
  });
});

test("closed email and password demo against loopback Supabase and FastAPI fixtures", { timeout: 180000 }, async (t) => {
  const fixture = await providers();
  t.after(() => fixture.server.closeAllConnections());
  t.after(() => fixture.server.close());
  const { origin, output } = await startApp(t, fixture, "password");
  const browser = new BrowserCookies();
  const aliceHeaders = { [HEADER]: fixture.account(ALICE) };
  const bobHeaders = { [HEADER]: fixture.account(BOB) };
  const passwordSignIn = (credentials, next = "/projects", originHeader = origin) =>
    browser.fetch(`${origin}/auth/password?${new URLSearchParams({ next })}`, {
      method: "POST", headers: { Origin: originHeader }, body: new URLSearchParams(credentials),
    });

  await t.test("generic credential errors, same-origin protection, and a closed registration flow", async () => {
    const page = await (await browser.fetch(`${origin}/sign-in`)).text();
    assert.match(page, /name="password"/);
    assert.doesNotMatch(page, /Continue with Google|Create your account/);

    const denied = await passwordSignIn(demoCredentials[ALICE], "/projects", "https://example.invalid");
    assert.equal(denied.status, 403);
    assert.equal(fixture.state.passwordAttempts, 0);
    for (const credentials of [
      { ...demoCredentials[ALICE], password: "incorrect-fixture-password" },
      { email: "unknown@briefready.example", password: "incorrect-fixture-password" },
    ]) {
      const result = await passwordSignIn(credentials, "//example.invalid");
      assert.equal(result.status, 303);
      assert.equal(result.headers.get("Location"), "/sign-in?next=%2Fprojects&reason=invalid");
      assert.equal(result.headers.get("Cache-Control"), "private, no-store");
      assert.equal(browser.values.size, 0);
    }
    const google = await browser.fetch(`${origin}/auth/google`, { method: "POST", headers: { Origin: origin } });
    assert.equal(google.headers.get("Location"), "/sign-in?next=%2Fprojects&reason=unavailable");
    const signup = await browser.fetch(`${origin}/auth/signup`, { method: "POST", headers: { Origin: origin } });
    assert.equal(signup.status, 404);
    assert.equal((await browser.fetch(`${origin}/api/projects`)).status, 401);
    assert.doesNotMatch(output(), /fixture-provider-detail|incorrect-fixture-password|alice-fixture-password/);
  });

  await t.test("only verified password sessions can create projects or download a private PDF", async () => {
    fixture.state.anonymousPasswordSession = true;
    try {
      const rejected = await passwordSignIn(demoCredentials[ALICE]);
      assert.equal(rejected.headers.get("Location"), "/sign-in?next=%2Fprojects&reason=unavailable");
      assert.equal(browser.values.size, 0);
    } finally {
      fixture.state.anonymousPasswordSession = false;
    }
    const alice = await passwordSignIn(demoCredentials[ALICE], "/projects/new");
    assert.equal(alice.headers.get("Location"), "/projects/new");
    assert.ok(alice.headers.getSetCookie().some((line) =>
      line.startsWith("briefready-auth=") && line.includes("HttpOnly") && /SameSite=lax/i.test(line)));
    const created = await browser.fetch(`${origin}/api/projects`, {
      method: "POST",
      headers: { ...aliceHeaders, Origin: origin, "Content-Type": "application/json" },
      body: JSON.stringify({ title: "Private demo project", original_request: "Synthetic archive brief." }),
    });
    assert.equal(created.status, 201);
    assert.equal(fixture.state.forwarded.at(-1).sub, ALICE);
    const pdfUrl = `${origin}/api/projects/${ALICE_PROJECT}/brief/pdf?expected_source_revision=${revision}&expected_edit_revision=${revision}`;
    const pdf = await browser.fetch(pdfUrl, { headers: aliceHeaders });
    assert.equal(pdf.headers.get("Content-Type"), "application/pdf");
    assert.match(await pdf.text(), /^%PDF-1\.4/);

    const bob = await passwordSignIn(demoCredentials[BOB], "https://example.invalid");
    assert.equal(bob.headers.get("Location"), "/projects");
    assert.equal((await browser.fetch(pdfUrl, { headers: aliceHeaders })).status, 409);
    assert.equal((await browser.fetch(pdfUrl, { headers: bobHeaders })).status, 404);
    const logout = await browser.fetch(`${origin}/auth/logout`, { method: "POST", headers: { ...bobHeaders, Origin: origin } });
    assert.equal(logout.status, 204);
    assert.equal(browser.values.size, 0);
    assert.equal((await browser.fetch(pdfUrl, { headers: bobHeaders })).status, 401);
  });

  await t.test("password sessions refresh and expired sessions cannot forward writes", async () => {
    fixture.state.expire = true;
    const previous = fixture.state.refreshes;
    const signedIn = await passwordSignIn(demoCredentials[ALICE]);
    assert.equal(signedIn.headers.get("Location"), "/projects");
    assert.equal(fixture.state.refreshes, previous + 1);

    const current = browser.values.get("briefready-auth");
    assert.ok(current?.startsWith("base64-"));
    const expired = JSON.parse(Buffer.from(current.slice(7), "base64url"));
    expired.expires_at = 1;
    browser.values.set("briefready-auth", "base64-" + Buffer.from(JSON.stringify(expired)).toString("base64url"));
    fixture.state.rejectRefresh = true;
    const before = fixture.state.forwarded.length;
    const denied = await browser.fetch(`${origin}/api/projects`, {
      method: "POST", headers: { ...aliceHeaders, Origin: origin, "Content-Type": "application/json" }, body: "{}",
    });
    fixture.state.rejectRefresh = false;
    assert.equal(denied.status, 401);
    assert.equal(fixture.state.forwarded.length, before);
  });

  const chrome = process.env.BRIEFREADY_TEST_CHROME
    ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
  await t.test("responsive password sign-in, private PDF, account switch and logout in Chrome",
    { skip: !existsSync(chrome) }, async (browserTest) => {
      await browserChecks(browserTest, chrome, fixture, origin, "password");
    });
});

test("local demo registration verifies the issued session and does not sign in duplicates", { timeout: 90000 }, async (t) => {
  const fixture = await providers();
  t.after(() => fixture.server.closeAllConnections());
  t.after(() => fixture.server.close());
  const { origin } = await startApp(t, fixture, "signup");
  const browser = new BrowserCookies();
  const credentials = { email: "new-fixture@briefready.example", password: "fixture-only-long-password" };
  const register = (jar, originHeader = origin) => jar.fetch(`${origin}/auth/signup?next=https%3A%2F%2Fexample.invalid`, {
    method: "POST", headers: { Origin: originHeader }, body: new URLSearchParams(credentials),
  });
  const page = await browser.fetch(`${origin}/sign-in?mode=register`);
  assert.ok(/autocomplete="new-password"/i.test(await page.text()), "Registration form should identify the new-password field");
  assert.equal((await register(browser, "https://example.invalid")).status, 403);
  assert.equal(fixture.state.registrations, 0);

  fixture.state.confirmationPending = true;
  const pending = await register(browser);
  assert.match(pending.headers.get("Location"), /reason=registration$/);
  assert.equal(browser.values.size, 0);
  fixture.state.confirmationPending = false;

  const created = await register(browser);
  assert.equal(created.status, 303);
  assert.equal(created.headers.get("Location"), "/projects");
  assert.ok(created.headers.getSetCookie().some((entry) => entry.includes("HttpOnly")));
  assert.equal((await browser.fetch(`${origin}/api/projects`, { headers: { [HEADER]: fixture.account(ALICE) } })).status, 200);
  const duplicateBrowser = new BrowserCookies();
  const duplicate = await register(duplicateBrowser);
  assert.match(duplicate.headers.get("Location"), /reason=registration$/);
  assert.equal(duplicateBrowser.values.size, 0);
});

test("public auth buckets ignore caller IP headers and apply a global ceiling", { timeout: 90000 }, async (t) => {
  const fixture = await providers();
  t.after(() => fixture.server.closeAllConnections());
  t.after(() => fixture.server.close());
  const secret = "fixture-only-ingress-key-not-a-real-secret";
  const { origin } = await startApp(t, fixture, "password", undefined, {
    BRIEFREADY_AUTH_IP_PER_MINUTE: "2", BRIEFREADY_AUTH_GLOBAL_PER_MINUTE: "4",
    BRIEFREADY_AUTH_BODY_BYTES: "128", BRIEFREADY_AUTH_INGRESS_SECRET: secret,
  });
  const browser = new BrowserCookies();
  const attempt = (headers, body = new URLSearchParams({ email: "invalid@briefready.example", password: "invalid-fixture" })) =>
    browser.fetch(`${origin}/auth/password`, { method: "POST", headers: { Origin: origin, ...headers }, body });
  assert.equal((await attempt({}, new URLSearchParams({ password: "x".repeat(200) }))).status, 413);
  assert.equal(fixture.state.passwordAttempts, 0);
  assert.equal((await attempt({ "X-Forwarded-For": "192.0.2.1", "X-BriefReady-Client-IP": "192.0.2.1" })).status, 303);
  const spoof = await attempt({ "X-Forwarded-For": "192.0.2.2", "X-BriefReady-Client-IP": "192.0.2.2" });
  assert.equal(spoof.status, 429);
  assert.ok(Number(spoof.headers.get("Retry-After")) >= 1);
  assert.equal((await spoof.json()).detail.code, "rate_limited");
  const asserted = { "X-BriefReady-Ingress": secret, "X-BriefReady-Client-IP": "192.0.2.1" };
  assert.equal((await attempt(asserted)).status, 303);
  assert.equal((await attempt({ ...asserted, "X-BriefReady-Client-IP": "::ffff:192.0.2.1" })).status, 303);
  const blocked = await browser.fetch(`${origin}/auth/callback`, {
    headers: { ...asserted, "X-BriefReady-Client-IP": "192.0.2.3", Accept: "text/html" },
  });
  assert.equal(blocked.status, 429);
  assert.match(await blocked.text(), /Try again shortly/);
  assert.equal(fixture.state.passwordAttempts, 3);
});

if (process.env.BRIEFREADY_VERIFY_LIVE_DEMO === "true") {
  test("live demo registration and project isolation with real Supabase", { timeout: 180000 }, async (t) => {
    const backend = fileURLToPath(new URL("../../backend/", import.meta.url));
    const frontendEnv = parseEnv(await readFile(join(workspace, ".env.local"), "utf8"));
    const backendEnv = parseEnv(await readFile(join(backend, ".env"), "utf8"));
    const projectUrl = frontendEnv.SUPABASE_URL?.replace(/\/$/, "");
    assert.ok(/^https:\/\/[a-z0-9]+\.supabase\.co$/.test(projectUrl ?? "")
      && /^sb_publishable_[A-Za-z0-9_-]+$/.test(frontendEnv.SUPABASE_PUBLISHABLE_KEY ?? "")
      && backendEnv.AUTH_ISSUER === `${projectUrl}/auth/v1`
      && backendEnv.AUTH_AUDIENCE === "authenticated" && backendEnv.AUTH_SIGNING_ALGORITHM === "ES256"
      && frontendEnv.BRIEFREADY_APP_ORIGIN === "http://127.0.0.1:3410"
      && frontendEnv.BRIEFREADY_API_BASE_URL === "http://127.0.0.1:8410"
      && frontendEnv.SUPABASE_GOOGLE_ENABLED === "false"
      && frontendEnv.SUPABASE_EMAIL_PASSWORD_ENABLED === "true"
      && frontendEnv.SUPABASE_DEMO_SIGNUP_ENABLED === "true", "Live demo environment does not match the approved configuration");

    const directory = await mkdtemp(join(tmpdir(), "briefready-live-demo-"));
    const ready = join(directory, "ready.json");
    const python = process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python";
    const server = spawn(join(backend, python), [
      "-B", "tests/history_fixture_server.py", "--live-auth", "--database", join(directory, "demo.sqlite"),
      "--port", new URL(frontendEnv.BRIEFREADY_API_BASE_URL).port, "--ready", ready,
      "--audit", join(directory, "mock-ai.log"),
    ], {
      cwd: backend, windowsHide: true, stdio: "ignore",
      env: {
        ...process.env, AUTH_ISSUER: backendEnv.AUTH_ISSUER,
        AUTH_AUDIENCE: backendEnv.AUTH_AUDIENCE, AUTH_SIGNING_ALGORITHM: backendEnv.AUTH_SIGNING_ALGORITHM,
      },
    });
    t.after(async () => {
      await stop(server);
      await removeFixture(directory, tmpdir());
    });
    await waitFor(() => {
      if (server.exitCode !== null) assert.fail("The isolated backend exited before it was ready.");
      return readFile(ready, "utf8").catch(() => null);
    }, "The isolated backend never became ready");
    await waitFor(async () => {
      if (server.exitCode !== null) assert.fail("The isolated backend exited before the health endpoint became available.");
      const health = await fetch(`${frontendEnv.BRIEFREADY_API_BASE_URL}/api/health`).catch(() => null);
      return health?.status === 200;
    }, "The isolated backend health endpoint did not become available");
    const direct = await fetch(`${frontendEnv.BRIEFREADY_API_BASE_URL}/api/projects`);
    assert.equal(direct.status, 401, "The live fixture must enforce backend authentication");

    const { origin } = await startApp(t, { setFrontend() {}, origin: projectUrl }, "signup", {
      BRIEFREADY_APP_ORIGIN: frontendEnv.BRIEFREADY_APP_ORIGIN,
      BRIEFREADY_API_BASE_URL: frontendEnv.BRIEFREADY_API_BASE_URL,
      SUPABASE_URL: projectUrl,
      SUPABASE_PUBLISHABLE_KEY: frontendEnv.SUPABASE_PUBLISHABLE_KEY,
    });
    assert.match(await (await fetch(origin)).text(), /Great work/);
    assert.equal((await new BrowserCookies().fetch(`${origin}/projects`)).status, 307);
    const credentials = Object.fromEntries([ALICE, BOB].map((id) => [id, {
      email: `briefready-demo-${randomUUID()}@example.com`,
      password: `Demo-${randomUUID()}!9`,
    }]));
    const login = (jar, id, action = "password", form = credentials[id], source = origin) =>
      jar.fetch(`${origin}/auth/${action}?next=%2Fprojects`, {
        method: "POST", headers: { Origin: source }, body: new URLSearchParams(form),
      });
    const alice = new BrowserCookies();
    const bob = new BrowserCookies();
    assert.equal((await login(alice, ALICE, "signup", credentials[ALICE], "https://example.invalid")).status, 403);
    for (const [jar, id] of [[alice, ALICE], [bob, BOB]]) {
      const signedUp = await login(jar, id, "signup");
      assert.ok(signedUp.status === 303 && signedUp.headers.get("Location") === "/projects",
        "Supabase registration did not return a verified session. Verify the dashboard settings.");
      assert.ok(signedUp.headers.getSetCookie().some((cookie) => cookie.includes("HttpOnly")));
    }
    const rejected = await login(new BrowserCookies(), ALICE, "password", { ...credentials[ALICE], password: randomUUID() });
    assert.match(rejected.headers.get("Location") ?? "", /reason=invalid$/);
    const duplicate = await login(new BrowserCookies(), ALICE, "signup");
    assert.match(duplicate.headers.get("Location") ?? "", /reason=registration$/);

    async function account(jar) {
      const response = await jar.fetch(`${origin}/projects`);
      assert.equal(response.status, 200);
      assert.match(response.headers.get("Cache-Control"), /no-store/);
      const match = /data-workspace-account="([a-f0-9]{64})"/.exec(await response.text());
      assert.ok(match, "The protected workspace did not render a verified session");
      return match[1];
    }
    const aliceAccount = await account(alice);
    const bobAccount = await account(bob);
    assert.ok(aliceAccount !== bobAccount, "The two demo identities must produce distinct sessions");
    const project = (jar, binding, path = "", method = "GET", payload) => jar.fetch(`${origin}/api/projects${path}`, {
      method, headers: { [HEADER]: binding, Origin: origin, "Content-Type": "application/json" },
      body: payload === undefined ? undefined : JSON.stringify(payload),
    });
    async function create(jar, binding, title) {
      const result = await project(jar, binding, "", "POST", {
        title, original_request: "Create a searchable archive for synthetic field notes.",
      });
      assert.equal(result.status, 201);
      return (await result.json()).id;
    }
    const aliceProject = await create(alice, aliceAccount, "Alice’s private brief");
    const bobProject = await create(bob, bobAccount, "Bob’s private brief");
    for (const [jar, binding, own, other] of [[alice, aliceAccount, aliceProject, bobProject], [bob, bobAccount, bobProject, aliceProject]]) {
      const list = await project(jar, binding);
      assert.equal(list.status, 200);
      assert.deepEqual((await list.json()).map(({ id }) => id), [own]);
      assert.equal((await project(jar, binding, `/${other}`)).status, 404);
    }
    assert.equal((await project(bob, aliceAccount)).status, 409);
    const analyze = await project(alice, aliceAccount, `/${aliceProject}/analyze`, "POST");
    assert.equal(analyze.status, 200);
    const briefPath = `/${aliceProject}/brief`;
    const snapshot = await (await project(alice, aliceAccount, briefPath)).json();
    const generation = await project(alice, aliceAccount, briefPath, "POST", {
      expected_source_revision: snapshot.current_source_revision, expected_edit_revision: snapshot.edit_revision,
    });
    assert.equal(generation.status, 200);
    const brief = await generation.json();
    const query = new URLSearchParams({
      expected_source_revision: brief.current_source_revision, expected_edit_revision: brief.edit_revision,
    });
    const pdfPath = `${briefPath}/pdf?${query}`;
    const pdf = await project(alice, aliceAccount, pdfPath);
    assert.equal(pdf.status, 200);
    assert.equal(pdf.headers.get("Content-Type"), "application/pdf");
    const filename = /^attachment;\s*filename="(briefready-[a-z0-9-]+\.pdf)"$/i.exec(pdf.headers.get("Content-Disposition") ?? "")?.[1];
    assert.ok(filename);
    assert.match((await pdf.text()).slice(0, 8), /^%PDF-/);
    assert.equal((await project(bob, bobAccount, pdfPath)).status, 404);
    assert.match(await readFile(join(directory, "mock-ai.log"), "utf8"), /^analyze\s*$/);
    t.diagnostic("Live registration, sign-in rejection, CSRF, isolated projects, mocked analysis and genuine PDF verified.");

    function forceRefresh(jar, reject) {
      const key = "briefready-auth";
      const parts = [...jar.values.keys()].filter((name) => name === key || name.startsWith(key + ".")).sort();
      const saved = parts.map((name) => jar.values.get(name)).join("");
      assert.ok(saved.startsWith("base64-"), "A server-managed session cookie was expected");
      const session = JSON.parse(Buffer.from(saved.slice(7), "base64url"));
      session.expires_at = 1;
      if (reject) session.refresh_token = randomUUID();
      for (const part of parts) jar.values.delete(part);
      const encoded = "base64-" + Buffer.from(JSON.stringify(session)).toString("base64url");
      if (encoded.length < 3000) jar.values.set(key, encoded);
      else encoded.match(/.{1,3000}/g).forEach((part, index) => jar.values.set(`${key}.${index}`, part));
    }
    forceRefresh(alice, false);
    const refresh = await alice.fetch(`${origin}/api/session`, { headers: { [HEADER]: aliceAccount } });
    assert.equal(refresh.status, 204);
    assert.ok(refresh.headers.getSetCookie().length > 0, "Supabase should issue refreshed session cookies");
    forceRefresh(alice, true);
    assert.equal((await project(alice, aliceAccount, "", "POST", { title: "Denied", original_request: "Expired session." })).status, 401);
    assert.equal((await bob.fetch(`${origin}/auth/logout`, { method: "POST", headers: { Origin: origin, [HEADER]: bobAccount } })).status, 204);
    assert.equal((await project(bob, bobAccount)).status, 401);
    t.diagnostic("Live refresh, failed-refresh expiration handling and logout verified.");

    const chrome = process.env.BRIEFREADY_TEST_CHROME
      ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
    await t.test("live Chrome password sign-in, PDF, account switching and logout", { skip: !existsSync(chrome) },
      (browserTest) => browserChecks(browserTest, chrome, null, origin, "password", { credentials, aliceProject, filename }));
  });
}
