import defaultTheme from "tailwindcss/defaultTheme";

/** @type {import('tailwindcss').Config} */
export default {
  // Tailwind only generates CSS for classes actually used in these files,
  // keeping the production bundle small.
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      // Custom colors make it easy to rebrand without hunting through components.
      colors: {
        brand: {
          50: "#eef2ff",
          100: "#e0e7ff",
          200: "#c7d2fe",
          300: "#a5b4fc",
          400: "#818cf8",
          500: "#6366f1",
          600: "#4f46e5",
          700: "#4338ca",
          800: "#3730a3",
          900: "#312e81",
          950: "#1e1b4b",
        },
        // Dark "leather notebook" palette — card bg stays lighter than the
        // page bg (50 > 100 > 200 > 300 in lightness, inverted vs. a normal
        // scale) so the layering logic from the light-cream version still
        // works unchanged; only the actual hues changed.
        paper: {
          50:  "#241c13",
          100: "#1a140d",
          200: "#2d2316",
          300: "#44341f",
          line: "#5a4830",
          ink: "#ece2cc",
          "ink-soft": "#a99877",
        },
      },
      fontFamily: {
        sans: ["Inter", ...defaultTheme.fontFamily.sans],
        hand: ["Caveat", "cursive"],
        serif: ["Source Serif 4", ...defaultTheme.fontFamily.serif],
      },
      boxShadow: {
        glow: "0 0 40px -8px rgba(99, 102, 241, 0.45)",
        "glow-sm": "0 0 20px -6px rgba(99, 102, 241, 0.4)",
      },
      keyframes: {
        fadeInUp: {
          "0%": { opacity: "0", transform: "translateY(6px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        fadeIn: {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
      },
      animation: {
        "fade-in-up": "fadeInUp 0.35s ease-out",
        "fade-in": "fadeIn 0.35s ease-out",
      },
      backgroundImage: {
        "grid-glow":
          "radial-gradient(circle at 15% 0%, rgba(99,102,241,0.16), transparent 35%), radial-gradient(circle at 85% 20%, rgba(139,92,246,0.12), transparent 40%)",
      },
    },
  },
  plugins: [],
};
