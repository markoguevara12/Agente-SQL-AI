"use client";

import { useState, type FormEvent } from "react";
import { setAdminKey } from "@/lib/admin-key";
import { checkAdminKey, messageOf } from "@/lib/client";

export function KeyForm({
  reason,
  onUnlock,
  onCancel,
  className = "mx-auto mt-[12dvh]",
}: {
  /** Para qué hace falta, si no es para toda la pantalla. */
  reason?: string;
  onUnlock?: (key: string) => void;
  onCancel?: () => void;
  className?: string;
}) {
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await checkAdminKey(key);
      setAdminKey(key);
      onUnlock?.(key);
    } catch (failure) {
      setError(messageOf(failure));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className={`card max-w-md p-6 ${className}`}>
      {reason && <p className="mb-4">{reason}</p>}
      <label htmlFor="admin-key" className="mb-1 block font-medium">
        Clave de administrador
      </label>
      <input
        id="admin-key"
        type="password"
        autoComplete="off"
        required
        autoFocus={reason !== undefined}
        value={key}
        onChange={(event) => setKey(event.target.value)}
        className="field"
      />
      <p className="mt-1 text-sm text-muted">
        La clave de administrador de esta instalación. Se olvida al recargar la página.
      </p>
      {error && (
        <p role="alert" className="mt-2 text-danger">
          {error}
        </p>
      )}
      <div className="mt-3 flex gap-2">
        <button type="submit" disabled={busy} className="button-primary">
          {reason ? "Continuar" : "Entrar"}
        </button>
        {onCancel && (
          <button type="button" disabled={busy} onClick={onCancel} className="button-quiet">
            Cancelar
          </button>
        )}
      </div>
    </form>
  );
}
