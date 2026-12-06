/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#101216",
        surface: "#1C1F26",
        primary: "#6366F1",
        accent: "#818CF8",
        text: "#F4F4F5",
        muted: "#9CA3AF",
        border: "#30333B",
        danger: "#F87171",
        success: "#4ADE80",
        warn: "#FBBF24",
      },
      fontFamily: { sans: ["var(--font-geist-sans)", "Inter", "system-ui", "sans-serif"], mono: ["var(--font-geist-mono)", "monospace"] },
    },
  },
  plugins: [],
};
