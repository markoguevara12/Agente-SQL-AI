import { Suspense } from "react";
import { connection } from "next/server";
import { Chat } from "@/components/chat";
import { readDatabases } from "@/lib/backend";

async function LoadedChat() {
  await connection();
  const { current } = await readDatabases();
  return <Chat database={current} />;
}

export default function Home() {
  return (
    <Suspense fallback={<p className="p-6 text-muted max-lg:pt-16">Cargando…</p>}>
      <LoadedChat />
    </Suspense>
  );
}
