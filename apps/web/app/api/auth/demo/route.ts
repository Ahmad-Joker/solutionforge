import { NextResponse } from "next/server";

import { API_BASE_URL, DEMO_ENABLED, forwardedHeaders, setTokens, upstreamJson, type TokenPair } from "@/lib/session";

export const maxDuration = 60; // a sleeping free-tier API can take ~30-60 s to wake

/**
 * "Try the demo": the API issues a session for the shared read-only guest and we keep it in
 * httpOnly cookies. There are no demo credentials anywhere: not in the page, not in this
 * route, not in an environment variable.
 */
export async function POST(req: Request): Promise<Response> {
  if (!DEMO_ENABLED) {
    return NextResponse.json({ error: { code: "not_found", message: "The demo is not enabled" } }, { status: 404 });
  }
  // A cross-site form cannot set this header: no one can be signed in to the demo unasked.
  if (req.headers.get("x-sf-csrf") !== "1") {
    return NextResponse.json({ error: { code: "csrf", message: "Missing CSRF header" } }, { status: 403 });
  }
  const { ok, status, data } = await upstreamJson(() =>
    fetch(`${API_BASE_URL}/api/v1/auth/demo`, {
      method: "POST",
      headers: forwardedHeaders(req),
      cache: "no-store",
    }),
  );
  if (!ok) return NextResponse.json(data, { status });
  const session = data as TokenPair & { organization_id: string };
  await setTokens(session);
  return NextResponse.json({ ok: true, organization_id: session.organization_id });
}
