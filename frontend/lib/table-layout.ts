import { formatCell } from "./format.ts";
import { isStatusColumn } from "./status.ts";
import type { QueryResult } from "./types.ts";

const CHARACTER = 7.6; // ancho promedio a 14 px, con margen
const HEADER_CHARACTER = 8.4; // mayúsculas espaciadas a 11 px
const PADDING = 40;
const COMFORTABLE = 14; // caracteres: un texto no se parte más angosto que esto
const WIDEST_WORD = 24;
const DATE = /^\d{4}-\d{2}/;

export type ColumnLayout = {
  numeric: boolean;
  status: boolean;
  /** Textos que se pueden partir en varias líneas. El resto va entero. */
  wraps: boolean;
  /** Tiene palabras larguísimas, como un enlace, que también se pueden partir. */
  breaksWords: boolean;
  /** Ancho desde el que se parte, en píxeles. */
  minWidth: number;
  /** Ancho para que nada se parta, en píxeles. */
  fullWidth: number;
};

const longest = (lengths: number[]) => lengths.reduce((a, b) => Math.max(a, b), 0);
const wordsOf = (text: string) => text.split(/\s+/).map((word) => word.length);

type Data = Pick<QueryResult, "columns" | "rows" | "titles" | "formats" | "currency">;

/** Cuánto ancho pide cada columna, por el largo de sus valores y de su título. */
export function layoutColumns({ columns, rows, titles, formats, currency }: Data): ColumnLayout[] {
  return columns.map((column, index) => {
    const numeric = formats[index] !== "text" && formats[index] !== "label";
    const status = isStatusColumn(column);
    const texts = rows.map((row) => formatCell(row[index], formats[index], currency));
    const isDate = rows.some((row) => DATE.test(String(row[index])));
    const wraps = formats[index] === "text" && !status && !isDate;

    const text = longest(texts.map((value) => value.length));
    const word = longest(texts.flatMap(wordsOf));
    const breakAt = Math.min(text, Math.max(COMFORTABLE, Math.min(word, WIDEST_WORD)));
    const header = longest(wordsOf(titles[index])) * HEADER_CHARACTER;
    return {
      numeric,
      status,
      wraps,
      breaksWords: wraps && word > WIDEST_WORD,
      minWidth: Math.ceil(Math.max((wraps ? breakAt : text) * CHARACTER, header)),
      fullWidth: Math.ceil(
        Math.max(text * CHARACTER, titles[index].length * HEADER_CHARACTER) + PADDING,
      ),
    };
  });
}

/** Ancho de la tabla sin partir ningún texto. */
export function tableWidth(data: Data) {
  return layoutColumns(data).reduce((sum, column) => sum + column.fullWidth, 0);
}
