import assert from "node:assert/strict";
import { test } from "node:test";
import {
  canSkipEncryption,
  EMPTY_CONNECTION,
  needsPassword,
  toDraft,
  withEngine,
} from "./connections.ts";
import type { SavedConnection } from "./types.ts";

const saved: SavedConnection = {
  name: "ventas",
  label: "Ventas",
  engine: "postgresql",
  host: "db.ejemplo.com",
  port: 5432,
  database: "ventas",
  schema: "datos",
  user: "lector",
  currency: "USD",
  password_in: "encrypted",
  active: true,
  mcp: false,
  admin: false,
  admin_only: false,
  unencrypted: false,
  network_risk: null,
};

test("el puerto sigue al motor, salvo que sea propio", () => {
  assert.equal(withEngine(EMPTY_CONNECTION, "oracle").port, 1521);
  assert.equal(withEngine({ ...EMPTY_CONNECTION, port: 6000 }, "oracle").port, 6000);
});

test("el esquema solo se conserva donde se usa", () => {
  const draft = toDraft(saved);
  assert.equal(withEngine(draft, "oracle").schema, "datos");
  assert.equal(withEngine(draft, "mysql").schema, null);
});

test("la contraseña se vuelve a pedir si cambia el destino o el usuario", () => {
  const draft = toDraft(saved);
  assert.equal(draft.password, "");
  assert.equal(needsPassword(draft, saved), false);
  assert.equal(needsPassword({ ...draft, label: "Otra", database: "otra" }, saved), false);
  assert.equal(needsPassword({ ...draft, host: "otro.com" }, saved), true);
  assert.equal(needsPassword({ ...draft, port: 1 }, saved), true);
  assert.equal(needsPassword({ ...draft, user: "otro" }, saved), true);
  assert.equal(needsPassword(EMPTY_CONNECTION, null), true);
});

test("la casilla de cifrado solo aparece fuera de esta máquina, y no en Oracle", () => {
  const draft = toDraft(saved);
  assert.equal(canSkipEncryption(draft), true);
  assert.equal(canSkipEncryption({ ...draft, host: " LocalHost " }), false);
  assert.equal(canSkipEncryption({ ...draft, host: "127.0.0.1" }), false);
  assert.equal(canSkipEncryption({ ...draft, engine: "oracle" }), false);
  assert.equal(canSkipEncryption({ ...draft, host: "" }), false);
});
