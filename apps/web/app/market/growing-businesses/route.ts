import { getGrowthIndex } from "../../../lib/api";

const headers = { "Cache-Control": "no-store", "X-Robots-Tag": "noindex", "Content-Type": "application/json" };

export async function GET(request: Request) {
  try {
    const response = await getGrowthIndex(request.signal);
    if (response.ok) return new Response(response.body, { headers });
  } catch {
    // Keep a failed index request isolated from the rest of the dashboard.
  }
  return Response.json({ error: "Index unavailable" }, { status: 503, headers });
}
