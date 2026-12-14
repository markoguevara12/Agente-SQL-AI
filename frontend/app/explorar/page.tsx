import type { Metadata } from "next";
import { ExplorerLoader } from "@/components/explorer-loader";

export const metadata: Metadata = { title: "Explorar la base" };

export default function ExplorePage() {
  return (
    <main className="h-full">
      <h1 className="sr-only">Explorar la base</h1>
      <ExplorerLoader />
    </main>
  );
}
