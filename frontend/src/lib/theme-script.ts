/**
 * Kept apart from theme.tsx (a client module) so the server layout can import
 * the plain string. See theme.tsx for how light / dark mode works.
 */
export const THEME_STORAGE_KEY = "relay-theme";

/** Inline script for <head>. Kept tiny and wrapped in try: it must never break the page. */
export const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem("${THEME_STORAGE_KEY}");var d=t==="dark"||((t!=="light")&&window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").matches);var e=document.documentElement;e.classList.toggle("dark",d);e.style.colorScheme=d?"dark":"light";}catch(_){}})();`;
