import { Suspense } from "react";
import { connection } from "next/server";
import { Chat } from "@/components/chat";
import { readBackend, readDatabases } from "@/lib/backend";

async function LoadedChat() {
  await connection();
  const { current } = await readDatabases();
  // Sin esperar: la pantalla aparece ya, y las preguntas cuando estén
  return <Chat database={current} examples={readExamples()} />;
}

async function readExamples() {
  // La primera vez de cada base, las escribe la IA. Con el backend caído, no hay ejemplos.
  const examples = await readBackend<{ questions: string[] }>("/examples", 90_000);
  return examples?.questions ?? [];
}

export default function Home() {
  return (
    <Suspense fallback={<p className="p-6 text-muted max-lg:pt-16">Cargando…</p>}>
      <LoadedChat />
    </Suspense>
  );
}
