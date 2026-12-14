export async function onRequest(context: {
  request: Request;
  env: { ASSETS: { fetch: (req: Request | string) => Promise<Response> } };
}): Promise<Response> {
  const url = new URL(context.request.url);
  url.pathname = "/c/_/index.html";
  return context.env.ASSETS.fetch(new Request(url.toString(), context.request));
}
