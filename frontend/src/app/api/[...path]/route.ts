/**
 * `/api/*` → backend FastAPI. Trình duyệt chỉ gọi tên miền của giao diện, nên cookie phiên là
 * cookie cùng tên miền (SameSite=Lax dùng được) — quyết định 8 trong docs/sprint-plan.md.
 *
 * Thân request và phản hồi đi thẳng qua dạng luồng (upload 20 MB, luồng SSE của rà soát), không
 * đệm cả vào bộ nhớ. proxy.ts không chạy cho đường dẫn này.
 */
import type { NextRequest } from "next/server";

import {
  clientIpFrom,
  crossSiteWrite,
  MAX_UPLOAD_MB,
  requestHeadersForBackend,
  responseHeadersForBrowser,
  tooLarge,
  upstreamUrl,
} from "@/lib/api/forwarding";
import { apiOrigin, trustedProxyHops, trustedProxySecret } from "@/lib/config";

type Context = { params: Promise<{ path: string[] }> };

async function forward(request: NextRequest, { params }: Context): Promise<Response> {
  const origin = apiOrigin();
  const { path } = await params;
  const target = upstreamUrl(origin, path, request.nextUrl.search);

  const secret = trustedProxySecret();
  const ip = clientIpFrom(request.headers.get("x-forwarded-for"), trustedProxyHops());
  const headers = requestHeadersForBackend(request.headers, secret && ip ? { ip, secret } : null);

  if (crossSiteWrite(request.method, request.headers)) {
    return Response.json({ detail: "Yêu cầu gửi từ trang web khác bị chặn." }, { status: 403 });
  }
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  if (hasBody && tooLarge(request.headers.get("content-length"))) {
    return Response.json({ detail: `File lớn hơn ${MAX_UPLOAD_MB} MB` }, { status: 413 });
  }
  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      // Bắt buộc khi thân request là luồng (Node fetch)
      ...(hasBody ? { duplex: "half" } : {}),
      redirect: "manual",
      cache: "no-store",
      signal: request.signal,
    } as RequestInit);
  } catch (error) {
    if (request.signal.aborted) return new Response(null, { status: 499 });
    console.error("Không gọi được backend", target.pathname, error);
    return Response.json(
      { detail: "Không kết nối được máy chủ. Thử lại sau ít phút." },
      { status: 502 },
    );
  }

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeadersForBrowser(upstream.headers, origin),
  });
}

export { forward as DELETE, forward as GET, forward as PATCH, forward as POST, forward as PUT };
