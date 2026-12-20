import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Source_Serif_4 } from "next/font/google";
import { connection } from "next/server";
import { Shell } from "@/components/shell";
import { readBackend, readDatabases } from "@/lib/backend";
import { PREFERENCES_SCRIPT } from "@/lib/preferences";
import type { Connection } from "@/lib/shell";
import "./globals.css";

const inter = Inter({ variable: "--font-inter", subsets: ["latin"] });
const sourceSerif = Source_Serif_4({ variable: "--font-source-serif", subsets: ["latin"] });
const jetbrainsMono = JetBrains_Mono({ variable: "--font-jetbrains-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "MG Assistant", template: "%s · MG Assistant" },
  description: "Preguntale a tu base de datos",
};

async function readConnection(): Promise<Connection> {
  await connection(); // se consulta en cada visita, no durante el build
  const [{ databases, current }, health, admin] = await Promise.all([
    readDatabases(),
    readBackend<{ database: string }>("/health"),
    readBackend<{ enabled: boolean; demo?: boolean }>("/admin/status"),
  ]);
  return {
    databases,
    current,
    databaseName: health?.database ?? null,
    adminEnabled: admin?.enabled ?? false,
    demo: admin?.demo ?? false,
  };
}

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="es"
      className={`${inter.variable} ${sourceSerif.variable} ${jetbrainsMono.variable} antialiased`}
      suppressHydrationWarning // el script de abajo agrega el tema y el estado del menú
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: PREFERENCES_SCRIPT }} />
      </head>
      <body>
        {/* Sin esperar: el menú aparece ya, y estos datos cuando lleguen */}
        <Shell connection={readConnection()}>{children}</Shell>
      </body>
    </html>
  );
}
