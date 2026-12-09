import { CardDetailClient } from "./CardDetailClient";

export function generateStaticParams(): Array<{ id: string }> {
  // Plantilla estática base servida por Cloudflare Pages `_redirects` para cualquier /card/<uuid>
  return [{ id: "_" }];
}

export default function CardDetailPage() {
  return <CardDetailClient />;
}
