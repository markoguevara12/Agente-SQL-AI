"use client";

import { useState, type FormEvent } from "react";
import { setAdminKey } from "@/lib/admin-key";
import { checkAdminKey, messageOf } from "@/lib/client";

export function KeyForm() {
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
    } catch (failure) {
      setError(messageOf(failure));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="card mx-auto mt-[12dvh] max-w-md p-6">
      <label htmlFor="admin-key" className="mb-1 block font-medium">
        Clave de administrador
      </label>
      <input
        id="admin-key"
        type="password"
        autoComplete="off"
        required
        value={key}
        onChange={(event) => setKey(event.target.value)}
        className="field"
      />
      <p className="mt-1 text-sm text-muted">
        Está en el archivo .env, en ADMIN_KEY. Se olvida al recargar la página.
      </p>
      {error && (
        <p role="alert" className="mt-2 text-danger">
          {error}
        </p>
      )}
      <button type="submit" disabled={busy} className="button-primary mt-3">
        Entrar
      </button>
    </form>
  );
}
