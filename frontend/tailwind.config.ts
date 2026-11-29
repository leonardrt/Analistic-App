import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        // Paleta Analistic — dark professional
        brand: {
          50:  "#eef2ff",
          500: "#6366f1",
          600: "#4f46e5",
          700: "#4338ca",
        },
        surface: {
          800: "#1e1e2e",
          900: "#13131f",
          950: "#0d0d18",
        },
      },
    },
  },
  plugins: [],
};

export default config;
