"use client";

import { useEffect, useState } from "react";
import { QueryError, readSchema } from "@/lib/client";
import type { DatabaseSchema } from "@/lib/types";
import { DiagramSkeleton } from "./diagram-skeleton";
import { Explorer } from "./explorer";

// Al volver a la pantalla se muestra este y se consulta de nuevo por detrás. Cambiar de base
// recarga la página, así que nunca es el de otra.
let known: DatabaseSchema | null = null;

export function ExplorerLoader() {
  const [schema, setSchema] = useState(known);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    readSchema().then(
      (fresh) => {
        // Si no cambió se conserva el mismo objeto, y el diagrama no se vuelve a dibujar
        if (JSON.stringify(fresh) !== JSON.stringify(known)) known = fresh;
        if (current) {
          setSchema(known);
          setError(null);
        }
      },
      (failure) => {
        if (current) {
          setError(failure instanceof QueryError ? failure.message : "Ocurrió un error inesperado.");
        }
      },
    );
    return () => {
      current = false;
    };
  }, []);

  if (schema?.tables.length === 0) {
    return <p className="p-6 max-lg:pt-16">La base no tiene tablas.</p>;
  }
  if (schema) return <Explorer schema={schema} />;
  if (!error) return <DiagramSkeleton />;
  return (
    <p role="alert" className="p-6 text-danger max-lg:pt-16">
      No se pudo leer el esquema. {error.replace(/\.?$/, ".")} Revisala y recargá la página, o elegí
      otra base.
    </p>
  );
}
