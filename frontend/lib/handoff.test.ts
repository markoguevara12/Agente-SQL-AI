import assert from "node:assert/strict";
import { test } from "node:test";
import { chatHandoff } from "./handoff.ts";

const ask = (question: string) => ({ kind: "ask" as const, question, sql: null });

test("guarda el pedido hasta que alguien lo reciba, y lo entrega una sola vez", () => {
  const received: unknown[] = [];
  chatHandoff.send(ask("primera"));
  const stop = chatHandoff.receive((value) => received.push(value));
  stop();
  chatHandoff.receive((value) => received.push(value))();
  assert.deepEqual(received, [ask("primera")]);
});

test("entrega en el momento si ya hay quien reciba", () => {
  const received: unknown[] = [];
  const stop = chatHandoff.receive((value) => received.push(value));
  chatHandoff.send({ kind: "new" });
  assert.deepEqual(received, [{ kind: "new" }]);
  stop();
});
