import { findAwardees } from "../../../lib/api";

const headers = { "Cache-Control": "no-store", "X-Robots-Tag": "noindex" };

export async function GET(request: Request) {
  const term = new URL(request.url).searchParams.get("q") ?? "";
  if (term.length > 200 || term.includes("\0")) {
    return Response.json({ error: "Invalid search term" }, { status: 400, headers });
  }
  try {
    return Response.json(await findAwardees(term.trim(), request.signal), { headers });
  } catch {
    return Response.json({ error: "Search unavailable" }, { status: 503, headers });
  }
}
