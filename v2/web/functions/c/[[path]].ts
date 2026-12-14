export async function onRequest(context: {
  request: Request;
  next: () => Promise<Response>;
  env: { ASSETS: { fetch: (req: Request | string) => Promise<Response> } };
}): Promise<Response> {
  const url = new URL(context.request.url);
  if (
    url.pathname === "/c/_" ||
    url.pathname === "/c/_/" ||
    url.pathname.startsWith("/c/_/")
  ) {
    return context.next();
  }
  const target = new URL("/c/_/", url.origin);
  return context.env.ASSETS.fetch(new Request(target.toString(), context.request));
}
