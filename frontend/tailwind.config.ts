import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#060813",
        mist: "#F3F5FB",
        brand: {
          DEFAULT: "rgb(var(--brand-rgb) / <alpha-value>)",
          dark: "rgb(var(--brand-rgb) / <alpha-value>)",
          soft: "rgb(var(--brand-rgb) / 0.10)",
        },
        pulse: "#22D3EE",
      },
      fontFamily: {
        display: ["'Bricolage Grotesque Variable'", "ui-sans-serif", "system-ui", "sans-serif"],
        sans: ["'Instrument Sans Variable'", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      keyframes: {
        draw: { to: { strokeDashoffset: "0" } },
        rise: { from: { opacity: "0", transform: "translateY(16px)" }, to: { opacity: "1", transform: "none" } },
        shimmer: { "100%": { transform: "translateX(100%)" } },
        pop: { from: { opacity: "0", transform: "scale(.97) translateY(4px)" }, to: { opacity: "1", transform: "none" } },
        toastin: { from: { opacity: "0", transform: "translateY(8px)" }, to: { opacity: "1", transform: "none" } },
        marquee: { to: { transform: "translateX(-50%)" } },
        ring: { "0%": { transform: "scale(.6)", opacity: ".8" }, "100%": { transform: "scale(2.2)", opacity: "0" } },
      },
      animation: {
        draw: "draw 1.6s cubic-bezier(.3,.6,.2,1) forwards",
        rise: "rise .8s cubic-bezier(.2,.7,.2,1) both",
        pop: "pop .22s ease-out",
        toastin: "toastin .2s ease-out",
        marquee: "marquee 40s linear infinite",
        ring: "ring 1.8s ease-out infinite",
      },
    },
  },
  plugins: [],
};

export default config;
