import type { Metadata } from "next";
import { ConnectionsPanel } from "@/components/connections-panel";

export const metadata: Metadata = { title: "Conexiones" };

export default function ConnectionsPage() {
  return (
    <main className="h-full overflow-y-auto px-5 pb-12 pt-16 lg:px-10 lg:pt-10">
      <h1 className="mb-2 text-3xl font-medium">Conexiones</h1>
      <ConnectionsPanel />
    </main>
  );
}
