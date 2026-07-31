// Full-stack round-trip: real Auth.js session cookies → Next /api/chat proxy →
// FastAPI (shared secret) → DB persistence → cross-user isolation.
const BASE = process.env.BASE || "http://localhost:3000";
const PW = "Test-passphrase-123!";
const A = { email: "itest_a@test.local", password: PW };
const B = { email: "itest_b@test.local", password: PW };

function makeJar() {
  const jar = new Map();
  return {
    header: () => [...jar].map(([k, v]) => `${k}=${v}`).join("; "),
    store: (res) => {
      const sc = res.headers.getSetCookie ? res.headers.getSetCookie() : [];
      for (const c of sc) {
        const [pair] = c.split(";");
        const i = pair.indexOf("=");
        const k = pair.slice(0, i).trim();
        const v = pair.slice(i + 1);
        if (v === "" || v === "deleted") jar.delete(k);
        else jar.set(k, v);
      }
    },
    hasSession: () => [...jar.keys()].some((k) => k.includes("session-token")),
  };
}

async function req(jar, path, opts = {}) {
  const res = await fetch(BASE + path, {
    ...opts,
    headers: { ...(opts.headers || {}), Cookie: jar.header() },
    redirect: "manual",
  });
  jar.store(res);
  return res;
}

async function signIn(jar, creds) {
  const { csrfToken } = await (await req(jar, "/api/auth/csrf")).json();
  const body = new URLSearchParams({
    csrfToken,
    email: creds.email,
    password: creds.password,
    callbackUrl: BASE,
    json: "true",
  }).toString();
  await req(jar, "/api/auth/callback/credentials", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  const session = await (await req(jar, "/api/auth/session")).json();
  return { hasCookie: jar.hasSession(), email: session?.user?.email ?? null };
}

async function chat(jar, query) {
  const res = await req(jar, "/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  const text = await res.text();
  let conversationId = null,
    refused = null,
    tokens = "";
  for (const line of text.split("\n")) {
    if (!line.startsWith("data:")) continue;
    try {
      const d = JSON.parse(line.slice(5).trim());
      if (d.conversationId) conversationId = d.conversationId;
      if ("refused" in d && "sources" in d) refused = d.refused;
      if (typeof d.text === "string") tokens += d.text;
    } catch {}
  }
  return { status: res.status, conversationId, refused, answerChars: tokens.length };
}

const out = {};

// A signs in and asks a question (out-of-scope → deterministic refusal, no LLM needed).
const jarA = makeJar();
out.signIn_A = await signIn(jarA, A);
const chatA = await chat(jarA, "What is the best pizza place near campus?");
out.chat_A = chatA;

// Persistence: the conversation and its two messages are saved for A.
const listA = await (await req(jarA, "/api/conversations")).json();
out.list_A_count = Array.isArray(listA) ? listA.length : listA;
const detail = await req(jarA, `/api/conversations/${chatA.conversationId}`);
const detailJson = await detail.json().catch(() => ({}));
out.detail_A = { status: detail.status, messageCount: detailJson?.messages?.length ?? null };

// Isolation: B signs in and tries to read A's conversation → must 404.
const jarB = makeJar();
out.signIn_B = await signIn(jarB, B);
const iso = await req(jarB, `/api/conversations/${chatA.conversationId}`);
out.isolation_B_reads_A = { status: iso.status, blocked: iso.status === 404 };

// Anonymous cannot list conversations.
out.anon_list_status = (await req(makeJar(), "/api/conversations")).status;

console.log(JSON.stringify(out, null, 2));

const ok =
  out.signIn_A.hasCookie &&
  out.signIn_A.email === A.email &&
  chatA.status === 200 &&
  !!chatA.conversationId &&
  chatA.refused === true &&
  out.list_A_count >= 1 &&
  out.detail_A.messageCount >= 2 &&
  out.isolation_B_reads_A.blocked &&
  out.anon_list_status === 401;

console.log(ok ? "\nROUND-TRIP OK" : "\nROUND-TRIP FAILED");
process.exit(ok ? 0 : 1);
