import { getOverview } from "../../../../lib/api";

export const dynamic = "force-dynamic";

export async function GET() {
  const headers = { "Cache-Control": "no-store" };
  try {
    const overview = await getOverview(AbortSignal.timeout(4000));
    if (overview.award_count > 0 && overview.source.last_successful_refresh) {
      return Response.json({ status: "ready", mode: "cyber-it" }, { headers });
    }
  } catch {
    // Report unavailability without exposing internal details.
  }
  return Response.json({ status: "not_ready" }, { status: 503, headers });
}
