"use client";

import {
  Suspense,
  useEffect,
  useEffectEvent,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { askQuestion, executeSql, QueryError } from "@/lib/client";
import { chatHandoff, type ChatRequest } from "@/lib/handoff";
import { addToHistory } from "@/lib/history";
import type {
  Database,
  MultiResult,
  PartSql,
  QueryPart,
  QueryResult,
  RuleProposal,
} from "@/lib/types";
import AvatarPixel from "./avatar-pixel";
import { DatabaseSelect } from "./database-select";
import { PlanPanel } from "./plan-panel";
import { QuestionBox } from "./question-box";
import { isSingleFigure, ResultView } from "./result-view";
import { RuleProposalView } from "./rule-proposal";
import { SqlEditor } from "./sql-editor";

/** Cuántas se muestran en el inicio. Las demás solo rotan en la caja. */
const SUGGESTIONS = 5;

/** Cuánto dura el festejo del avatar al llegar una respuesta. */
const DONE_MS = 2200;
const AVATAR_SIZE = 108; // unos 81 px de dibujo: el resto es aire para el salto y las chispas

type Turn = {
  id: number;
  question: string;
  busy: boolean;
  sql: string | null;
  result: QueryResult | null;
  /** Si la pregunta pedía varias cosas: una consulta por parte, como un tablero. */
  parts: QueryPart[] | null;
  /** Si en lugar de preguntar se dictó una regla de negocio. */
  proposal: RuleProposal | null;
  error: string | null;
};

function describeResult(result: QueryResult) {
  const count = result.rows.length;
  const rows = `${count.toLocaleString("es-CR")} ${count === 1 ? "fila" : "filas"}`;
  const more = result.truncated
    ? " Hay más: la tabla, el gráfico y el CSV incluyen solo las primeras."
    : "";
  return `${rows} en ${result.duration_ms.toLocaleString("es-CR")} ms.${more}`;
}

/** Una parte de una pregunta de varias: su título, su respuesta y su SQL. */
function PartView({
  part,
  busy,
  onRun,
}: {
  part: QueryPart;
  busy: boolean;
  onRun: (sql: string) => void;
}) {
  const { result } = part;
  // Una sola cifra entra en media fila; una tabla o un gráfico usan todo el ancho
  const small = !result || isSingleFigure(result);
  return (
    <section className={`card min-w-0 p-4 ${small ? "" : "md:col-span-2"}`}>
      {part.title && (
        <h3 className="mb-2 font-sans font-medium text-balance">
          {part.title}
        </h3>
      )}
      {part.error && <p className="text-danger">{part.error}</p>}
      {result && (
        <>
          <p className={isSingleFigure(result) ? "sr-only" : "text-pretty"}>
            {result.summary}
          </p>
          <p className="mt-1 text-sm text-muted">{describeResult(result)}</p>
          {result.rows.length > 0 && (
            <div className="mt-3">
              <ResultView key={result.sql} result={result} />
            </div>
          )}
        </>
      )}
      <div className="mt-2">
        <SqlEditor
          key={part.sql}
          sql={part.sql}
          busy={busy}
          defaultOpen={part.error !== null}
          onRun={onRun}
        />
      </div>
    </section>
  );
}

function TurnView({
  turn,
  canAnalyze,
  onRun,
  onRunPart,
}: {
  turn: Turn;
  canAnalyze: boolean;
  onRun: (sql: string) => void;
  onRunPart: (index: number, sql: string) => void;
}) {
  const { result } = turn;
  return (
    <article
      className="appear mb-10 border-b border-line pb-10"
      aria-busy={turn.busy}
    >
      <h2 className="mb-4 text-2xl font-medium text-balance">
        {turn.question}
      </h2>
      <div aria-live="polite">
        {turn.busy && (
          <p className="prose-answer text-muted motion-safe:animate-pulse">
            Consultando…
          </p>
        )}
        {turn.error && <p className="prose-answer text-danger">{turn.error}</p>}
        {result && !turn.busy && (
          <>
            {/* Una sola cifra ya se lee en su tarjeta: la frase queda para el lector de pantalla */}
            <p
              className={
                isSingleFigure(result) ? "sr-only" : "prose-answer text-pretty"
              }
            >
              {result.summary}
            </p>
            <p className="mt-1 text-sm text-muted">{describeResult(result)}</p>
          </>
        )}
      </div>

      {turn.proposal && <RuleProposalView proposal={turn.proposal} />}

      {turn.parts && (
        <div className="grid gap-4 md:grid-cols-2">
          {turn.parts.map((part, index) => (
            <PartView
              key={`${index} ${part.sql}`}
              part={part}
              busy={turn.busy}
              onRun={(sql) => onRunPart(index, sql)}
            />
          ))}
        </div>
      )}

      {result && result.rows.length > 0 && (
        <div className={`mt-5 ${turn.busy ? "opacity-50" : ""}`}>
          {/* La clave vuelve al gráfico automático con cada consulta nueva */}
          <ResultView key={result.sql} result={result} />
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-baseline gap-x-4 [&>details[open]]:basis-full [&>section:has(h3)]:basis-full">
        {turn.sql && (
          // La clave reinicia el editor cuando cambia el SQL ejecutado
          <SqlEditor
            key={turn.sql}
            sql={turn.sql}
            busy={turn.busy}
            defaultOpen={turn.error !== null}
            onRun={onRun}
          />
        )}
        {canAnalyze && turn.sql && result && !turn.busy && (
          <PlanPanel
            key={`plan ${turn.sql}`}
            sql={turn.sql}
            question={turn.question}
          />
        )}
      </div>
    </article>
  );
}

/** Al empezar la conversación, la caja y el avatar se deslizan hasta su nuevo lugar. */
function useGlide(started: boolean) {
  const box = useRef<HTMLDivElement>(null);
  const avatar = useRef<HTMLSpanElement>(null);
  const before = useRef<(DOMRect | undefined)[]>([]);

  useLayoutEffect(() => {
    const from = before.current;
    before.current = [];
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    [box, avatar].forEach(({ current }, index) => {
      const start = from[index];
      if (!current || !start) return;
      const end = current.getBoundingClientRect();
      const move = `translate(${start.left - end.left}px, ${start.top - end.top}px)`;
      current.animate([{ transform: move }, { transform: "none" }], {
        duration: 350,
        easing: "cubic-bezier(0.2, 0, 0, 1)",
      });
    });
  }, [started]);

  function remember() {
    before.current = [box, avatar].map((ref) =>
      ref.current?.getBoundingClientRect(),
    );
  }
  return [box, avatar, remember] as const;
}

export function Chat({
  database,
  examples: loadingExamples,
}: {
  database: Database | null;
  /** Preguntas propuestas por la IA para esta base. Vacío si no se pudieron generar. */
  examples: Promise<string[]>;
}) {
  const databaseName = database?.name ?? "";
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [examples, setExamples] = useState<string[] | null>(null); // null: todavía no llegaron
  const [celebrating, setCelebrating] = useState(false);
  const nextId = useRef(1);
  /** Cambia con «Nueva pregunta»: lo que responda tarde es de una conversación cerrada. */
  const conversation = useRef(0);
  const lastTurn = useRef<HTMLDivElement>(null);
  const started = turns.length > 0;
  const busy = turns.some((turn) => turn.busy);
  const [boxRef, avatarRef, rememberPlace] = useGlide(started);

  useEffect(() => {
    if (turns.length > 0) lastTurn.current?.scrollIntoView({ block: "start" });
  }, [turns.length]);

  useEffect(() => {
    let current = true;
    loadingExamples.then(
      (questions) => current && setExamples(questions),
      () => current && setExamples([]),
    );
    return () => {
      current = false;
    };
  }, [loadingExamples]);

  useEffect(() => {
    if (!celebrating) return;
    const timer = setTimeout(() => setCelebrating(false), DONE_MS);
    return () => clearTimeout(timer);
  }, [celebrating]);

  function update(id: number, changes: Partial<Turn>) {
    setTurns((all) =>
      all.map((turn) => (turn.id === id ? { ...turn, ...changes } : turn)),
    );
  }

  function addTurn(text: string, sql: string | null) {
    if (!started) rememberPlace();
    const id = nextId.current++;
    const turn = {
      id,
      question: text,
      busy: true,
      sql,
      result: null,
      parts: null,
      proposal: null,
      error: null,
    };
    setTurns((all) => [...all, turn]);
    return id;
  }

  async function run(
    id: number,
    text: string,
    sql: string | null,
    request: () => Promise<QueryResult | MultiResult | RuleProposal>,
  ) {
    const asked = conversation.current;
    setCelebrating(false);
    try {
      const result = await request();
      if (asked === conversation.current) setCelebrating(true);
      if ("rule" in result) {
        update(id, { busy: false, proposal: result });
        return;
      }
      if ("parts" in result) {
        update(id, {
          busy: false,
          parts: result.parts,
          sql: null,
          error: null,
        });
        const worked = result.parts.filter((p) => p.result);
        if (worked.length > 0) {
          addToHistory(
            databaseName,
            text,
            worked.map((p) => p.sql).join(";\n\n"),
            worked,
          );
        }
        return;
      }
      update(id, { busy: false, result, sql: result.sql, error: null });
      addToHistory(databaseName, text, result.sql);
    } catch (error) {
      const known = error instanceof QueryError ? error : null;
      update(id, {
        busy: false,
        result: null,
        sql: known?.sql ?? sql,
        error: known?.message ?? "Ocurrió un error inesperado.",
      });
    }
  }

  function ask(text: string) {
    if (busy) return;
    // La última respuesta da contexto a preguntas como «¿y en Heredia?»
    const last = turns.findLast((turn) => turn.result && turn.sql);
    const previous = last?.sql
      ? { question: last.question, sql: last.sql }
      : null;
    setQuestion("");
    run(addTurn(text, null), text, null, () => askQuestion(text, previous));
  }

  // Pedidos del menú y del explorador. Al volver, Next.js reutiliza el chat y repite el efecto.
  const onRequest = useEffectEvent((request: ChatRequest) => {
    if (request.kind === "new") {
      conversation.current++;
      setTurns([]);
      setQuestion("");
      setCelebrating(false);
    } else if (busy) {
      setQuestion(request.question);
    } else if (request.parts) {
      const { question: text, parts } = request;
      run(addTurn(text, null), text, null, () => runParts(text, parts));
    } else if (request.sql !== null) {
      const { question: text, sql } = request;
      run(addTurn(text, sql), text, sql, () => executeSql(sql, text));
    } else {
      ask(request.question);
    }
  });
  useEffect(() => chatHandoff.receive((request) => onRequest(request)), []);

  /** Desde Recientes: cada parte se corre tal cual, sin la IA. */
  async function runParts(
    text: string,
    parts: PartSql[],
  ): Promise<MultiResult> {
    const settled = await Promise.allSettled(
      parts.map((p) => executeSql(p.sql, text)),
    );
    return {
      parts: parts.map((part, index) => {
        const outcome = settled[index];
        return outcome.status === "fulfilled"
          ? { ...part, result: outcome.value, error: null }
          : {
              ...part,
              result: null,
              error:
                outcome.reason instanceof QueryError
                  ? outcome.reason.message
                  : "Ocurrió un error inesperado.",
            };
      }),
    };
  }

  /** El SQL editado de una parte se corre solo, y reemplaza esa parte. */
  async function runPart(turn: Turn, index: number, sql: string) {
    if (busy || !turn.parts) return;
    update(turn.id, { busy: true });
    const [part] = (
      await runParts(turn.question, [{ title: turn.parts[index].title, sql }])
    ).parts;
    setTurns((all) =>
      all.map((t) =>
        t.id === turn.id && t.parts
          ? {
              ...t,
              busy: false,
              parts: t.parts.map((p, i) => (i === index ? part : p)),
            }
          : t,
      ),
    );
  }

  function runEdited(turn: Turn, sql: string) {
    if (busy) return;
    update(turn.id, { busy: true, error: null });
    run(turn.id, turn.question, sql, () => executeSql(sql, turn.question));
  }

  const avatar = (
    <span ref={avatarRef} aria-hidden className="block shrink-0">
      <AvatarPixel
        size={AVATAR_SIZE}
        state={busy ? "thinking" : celebrating ? "done" : "idle"}
      />
    </span>
  );

  return (
    <main className="h-full overflow-y-auto">
      <div
        className={`mx-auto flex min-h-full w-full flex-col px-4 ${started ? "max-w-[1132px]" : "max-w-3xl justify-center py-16"}`}
      >
        {started ? (
          <div className="flex-1 pb-28 pt-16 lg:pt-10">
            {turns.map((turn, index) => (
              <div
                key={turn.id}
                ref={index === turns.length - 1 ? lastTurn : undefined}
                // El último turno ocupa la pantalla: así queda arriba aunque la respuesta tarde
                className="scroll-mt-16 last:min-h-[calc(100dvh-19rem)] lg:scroll-mt-10"
              >
                <TurnView
                  turn={turn}
                  // El análisis de planes solo está hecho para PostgreSQL
                  canAnalyze={database?.engine === "postgresql"}
                  onRun={(sql) => runEdited(turn, sql)}
                  onRunPart={(index, sql) => runPart(turn, index, sql)}
                />
              </div>
            ))}
          </div>
        ) : (
          <div className="mb-5 flex items-end justify-center gap-2">
            {avatar}
            <h1 className="pb-4 text-2xl font-medium text-balance sm:text-4xl">
              ¿Qué querés saber de tus datos?
            </h1>
          </div>
        )}

        <div className={started ? "sticky bottom-0 z-10 pb-3" : ""}>
          {started && (
            <>
              {/* Tapa lo que pasa por debajo, desde donde terminan las esquinas de la caja */}
              <div
                aria-hidden
                className="absolute -inset-x-4 bottom-0 top-6 -z-10 bg-surface"
              />
              {/* La respuesta se desvanece antes de llegar al avatar */}
              <div
                aria-hidden
                className="pointer-events-none absolute -inset-x-4 bottom-full -z-10 -mb-6 h-34 bg-linear-to-t from-surface from-65% to-transparent"
              />
            </>
          )}
          {/* Las respuestas usan todo el ancho; la caja no */}
          <div ref={boxRef} className="relative mx-auto max-w-3xl">
            {started && (
              <div className="pointer-events-none absolute bottom-full left-3 -mb-px">
                {avatar}
              </div>
            )}
            <QuestionBox
              value={question}
              busy={busy}
              large={!started}
              examples={examples ?? []}
              onChange={setQuestion}
              onAsk={ask}
            />
            <div className="mt-1.5 flex min-h-8 px-2">
              <Suspense>
                <DatabaseSelect placement="down" />
              </Suspense>
            </div>
          </div>
        </div>

        {!started && (
          <section aria-label="Preguntas sugeridas" className="appear mt-8">
            {/* Mientras llegan se reserva su lugar, para que la caja no salte */}
            <ul
              className={`flex flex-wrap content-start justify-center gap-2 ${examples ? "" : "min-h-53"}`}
            >
              {examples?.slice(0, SUGGESTIONS).map((example) => (
                <li key={example}>
                  <button
                    type="button"
                    onClick={() => ask(example)}
                    className="button-quiet appear rounded-2xl px-4 py-2 text-left"
                  >
                    {example}
                  </button>
                </li>
              ))}
            </ul>
            <p className="mt-5 text-center text-sm text-muted text-balance">
              También podés enseñarle tus criterios: dictáselos acá o cargalos
              en Reglas.
            </p>
          </section>
        )}
      </div>
    </main>
  );
}
