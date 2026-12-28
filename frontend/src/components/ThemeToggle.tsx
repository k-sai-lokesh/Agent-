import { useTheme } from "../hooks/useTheme";

export default function ThemeToggle() {
  const { theme, toggle } = useTheme();
  return (
    <button
      type="button"
      onClick={toggle}
      className="rounded-md border border-slate-300 px-3 py-1 text-sm dark:border-indigo-400/30"
    >
      {theme === "dark" ? "Light theme" : "Dark theme"}
    </button>
  );
}
