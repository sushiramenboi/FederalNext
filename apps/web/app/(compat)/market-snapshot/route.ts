// Keep existing bookmarks on the same host and preserve the query string.
export function GET(request: Request) {
  const query = new URL(request.url).search;
  return new Response(null, { status: 307, headers: { Location: "/market" + query } });
}
