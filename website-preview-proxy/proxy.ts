import { NextResponse, type NextRequest } from "next/server";

const previewPath = /^\/api\/v0-preview\/([^/]+)(?:\/|$)/;

export function proxy(request: NextRequest) {
  const referer = request.headers.get("referer");
  if (!referer || !URL.canParse(referer)) return NextResponse.next();

  const refererUrl = new URL(referer);
  if (refererUrl.origin !== request.nextUrl.origin) return NextResponse.next();

  const match = refererUrl.pathname.match(previewPath);
  if (!match) return NextResponse.next();

  const chatId = match[1];
  const ticket = refererUrl.searchParams.get("ticket");
  if (!ticket) return NextResponse.next();

  const proxyUrl = request.nextUrl.clone();
  proxyUrl.pathname = `/api/v0-preview/${chatId}${request.nextUrl.pathname}`;
  proxyUrl.searchParams.set("ticket", ticket);

  return NextResponse.redirect(proxyUrl, 307);
}

export const config = {
  matcher: "/((?!api/v0-preview/).*)",
};
