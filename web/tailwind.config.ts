import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ivory: "#FAF8F5",
        surface: "#FFFFFF",
        sand: "#F3EFE8",
        borderWarm: "#E7E0D6",
        charcoal: "#171717",
        stoneMuted: "#57534E",
        accent: {
          DEFAULT: "#EA580C",
          hover: "#C2410C",
          soft: "#FFF7ED",
          brand: "#F97316",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "sans-serif"],
        display: ["Manrope", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
