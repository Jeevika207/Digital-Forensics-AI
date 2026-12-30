/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#080D16",
        sidebar: "#0D1420",
        card: "#111B2B",
        cardHover: "#152236",
        borderSubtle: "#1E2D45",
        accent: "#38BDF8",
        accentSoft: "rgba(56, 189, 248, 0.14)",
        success: "#10B981",
        warning: "#F59E0B",
        critical: "#EF4444",
        ai: "#A78BFA",
        textPrimary: "#F1F5F9",
        textSecondary: "#94A3B8",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
        mono: ["JetBrains Mono", "Cascadia Code", "Fira Code", "ui-monospace", "SFMono-Regular", "monospace"],
      },
    },
  },
  plugins: [],
};
