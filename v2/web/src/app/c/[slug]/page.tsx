import { PublicCardView } from "./PublicCardView";

export function generateStaticParams() {
  return [{ slug: "_" }];
}

export default function PublicCardPage() {
  return <PublicCardView />;
}
