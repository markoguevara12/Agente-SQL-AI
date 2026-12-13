// Tema y menú contraído: se guardan en este navegador y se aplican como atributos de <html>.
const THEME_KEY = "mg-assistant:tema";
const SIDEBAR_KEY = "mg-assistant:menu";

/** Corre antes de pintar la página, para que no parpadee con el tema o el menú equivocados. */
export const PREFERENCES_SCRIPT = `try {
  const root = document.documentElement;
  const theme = localStorage.getItem("${THEME_KEY}");
  if (theme === "light" || theme === "dark") root.dataset.theme = theme;
  if (localStorage.getItem("${SIDEBAR_KEY}") === "collapsed") root.dataset.sidebar = "collapsed";
} catch {}`;

function remember(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    // Sin almacenamiento, dura lo que dure la página
  }
}

export function toggleTheme() {
  const root = document.documentElement;
  const system = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  const next = (root.dataset.theme ?? system) === "dark" ? "light" : "dark";
  // Si coincide con el sistema, no se fija: vuelve a seguirlo
  if (next === system) delete root.dataset.theme;
  else root.dataset.theme = next;
  remember(THEME_KEY, next === system ? null : next);
}

export function toggleSidebar() {
  const root = document.documentElement;
  const collapse = root.dataset.sidebar !== "collapsed";
  if (collapse) root.dataset.sidebar = "collapsed";
  else delete root.dataset.sidebar;
  remember(SIDEBAR_KEY, collapse ? "collapsed" : null);
}
