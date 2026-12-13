import { tokenizeSql } from "@/lib/sql-tokens";

export function SqlTokens({ sql }: { sql: string }) {
  return tokenizeSql(sql).map((token, index) =>
    token.kind === "plain" ? (
      token.text
    ) : (
      <span key={index} className={`sql-${token.kind}`}>
        {token.text}
      </span>
    ),
  );
}

export function SqlCode({ sql }: { sql: string }) {
  return (
    <pre className="sql-text my-3 rounded-2xl border border-line bg-code">
      <SqlTokens sql={sql} />
    </pre>
  );
}
