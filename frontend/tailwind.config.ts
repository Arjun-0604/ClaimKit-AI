import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 50: "#F1F5F9", 100: "#E2E8F0", 700: "#14305A", 800: "#0F274A", 900: "#0B1F3A", 950: "#07142A" },
        verified: { DEFAULT: "#15803D", soft: "#DCFCE7" },
        warn: { DEFAULT: "#C2410C", soft: "#FFEDD5" },
        danger: { DEFAULT: "#B91C1C", soft: "#FEE2E2" },
      },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "Segoe UI", "Roboto", "sans-serif"] },
      boxShadow: { card: "0 1px 2px rgba(11,31,58,0.06), 0 4px 16px rgba(11,31,58,0.06)" },
      keyframes: { fadeUp: { "0%": { opacity: "0", transform: "translateY(6px)" }, "100%": { opacity: "1", transform: "translateY(0)" } } },
      animation: { fadeUp: "fadeUp 0.35s ease-out both" },
    },
  },
  plugins: [],
};
export default config;
