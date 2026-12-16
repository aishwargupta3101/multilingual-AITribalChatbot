import { proxyPreviewRequest } from "@/lib/preview";
import { verifyPreviewTicket } from "@/lib/ticket";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type RouteContext = {
  params: Promise<{ chatId: string; path?: string[] }>;
};

async function handler(request: Request, context: RouteContext) {
  const { chatId, path = [] } = await context.params;
  const ticket = new URL(request.url).searchParams.get("ticket");

  try {
    if (!verifyPreviewTicket(ticket, chatId)) {
      return new Response("Preview access expired or invalid.", {
        status: 403,
        headers: { "Cache-Control": "no-store" },
      });
    }

    return await proxyPreviewRequest(request, chatId, path);
  } catch (error) {
    console.error("v0 preview proxy error:", error);
    return new Response("Preview is temporarily unavailable.", {
      status: 502,
      headers: { "Cache-Control": "no-store" },
    });
  }
}

export {
  handler as DELETE,
  handler as GET,
  handler as HEAD,
  handler as OPTIONS,
  handler as PATCH,
  handler as POST,
  handler as PUT,
};
