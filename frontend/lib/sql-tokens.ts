export type SqlToken = {
  kind: "keyword" | "function" | "string" | "number" | "comment" | "plain";
  text: string;
};

const KEYWORDS = new Set(
  `add all alter and any apply as asc begin between by cascade case check column commit constraint
  create cross current_date current_timestamp date day default delete desc distinct drop else end
  except execute exists extract fetch first following for foreign from full grant group having if
  ilike in index inner insert intersect interval into is join key last lateral left like limit merge
  minus month natural next not null nulls offset on only or order outer over partition preceding
  primary recursive references revoke right rollback row rows select set table then ties top
  truncate unbounded union unique update using values view when where window with year`.split(/\s+/),
);

// Un texto o comentario sin cerrar llega hasta el final: pasa mientras se escribe
const PATTERN =
  /(--[^\n]*|\/\*[\s\S]*?(?:\*\/|$))|('(?:[^']|'')*(?:'|$))|(?:"[^"]*"?|`[^`]*`?|\[[^\]\n]*\])|(\b\d+(?:\.\d+)?\b)|([\p{L}_][\p{L}\p{N}_$#]*)/gu;

/** Separa el SQL para colorearlo. No lo interpreta: unir los textos da siempre el original. */
export function tokenizeSql(sql: string): SqlToken[] {
  const tokens: SqlToken[] = [];
  const push = (kind: SqlToken["kind"], text: string) => {
    const last = tokens.at(-1);
    if (kind === "plain" && last?.kind === "plain") last.text += text;
    else if (text) tokens.push({ kind, text });
  };
  let position = 0;
  for (const match of sql.matchAll(PATTERN)) {
    push("plain", sql.slice(position, match.index));
    position = match.index + match[0].length;
    const [whole, comment, string, number, word] = match;
    if (comment) push("comment", comment);
    else if (string) push("string", string);
    else if (number) push("number", number);
    else if (word && KEYWORDS.has(word.toLowerCase())) push("keyword", word);
    else if (word && /^\s*\(/.test(sql.slice(position, position + 8))) push("function", word);
    else push("plain", whole);
  }
  push("plain", sql.slice(position));
  return tokens;
}
