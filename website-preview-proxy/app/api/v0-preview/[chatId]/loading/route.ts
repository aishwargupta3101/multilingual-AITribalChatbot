import { verifyPreviewTicket } from "@/lib/ticket";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(
  request: Request,
  { params }: { params: Promise<{ chatId: string }> },
) {
  const { chatId } = await params;
  const url = new URL(request.url);
  const ticket = url.searchParams.get("ticket");
  const returnTo = url.searchParams.get("returnTo");

  if (!verifyPreviewTicket(ticket, chatId)) {
    return new Response("Preview access expired or invalid.", { status: 403 });
  }

  // Only allow a relative path on this preview proxy origin.
  const safeReturnTo =
    returnTo && returnTo.startsWith(`/api/v0-preview/${encodeURIComponent(chatId)}/`)
      ? returnTo
      : `/api/v0-preview/${encodeURIComponent(chatId)}/?ticket=${encodeURIComponent(ticket ?? "")}`;

  const safeTarget = safeReturnTo.replace(/&/g, "&amp;").replace(/"/g, "&quot;");

  return new Response(
    `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="3;url=${safeTarget}">
<title>Preparing preview</title>
<style>
body{font:15px system-ui;background:#f5faf6;color:#214d34;display:grid;min-height:100vh;place-items:center}
main{padding:32px;text-align:center;background:white;border:1px solid #dcebe0;border-radius:18px}
</style>
</head>
<body><main><h2>Preparing your website preview…</h2><p>The isolated v0 sandbox is starting or refreshing.</p></main></body>
</html>`,
    {
      headers: {
        "Cache-Control": "no-store",
        "Content-Type": "text/html; charset=utf-8",
        "Referrer-Policy": "same-origin",
      },
    },
  );
}
