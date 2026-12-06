import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#FAFAFA",
        surface: "#FFFFFF",
        border: "#E2E8F0",
        ink: {
          DEFAULT: "#0F172A",
          muted: "#475569",
          subtle: "#64748B",
        },
        accent: {
          DEFAULT: "#1E3A8A",
          hover: "#1E40AF",
          soft: "#EFF6FF",
          border: "#BFDBFE",
        },
        status: {
          success: "#047857",
          successBg: "#ECFDF5",
          successBorder: "#A7F3D0",
          warning: "#B45309",
          warningBg: "#FFFBEB",
          warningBorder: "#FDE68A",
          danger: "#B91C1C",
          dangerBg: "#FEF2F2",
          dangerBorder: "#FECACA",
        },
      },
      boxShadow: {
        card: "0 1px 2px rgba(15, 23, 42, 0.04)",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      borderRadius: {
        md: "6px",
      },
    },
  },
  plugins: [],
};

export default config;
