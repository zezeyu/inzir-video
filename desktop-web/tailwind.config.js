/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        primary: {
          DEFAULT: "#2563EB",
          dark: "#1D4ED8",
          tint: "#EAF1FF",
        },
        ink: {
          DEFAULT: "#0F172A",
          soft: "#475569",
          mute: "#94A3B8",
        },
        line: "#E6EAF2",
        canvas: "#F5F7FB",
        success: "#16A34A",
        warn: "#F59E0B",
      },
      borderRadius: {
        card: "18px",
        sheet: "20px",
      },
      boxShadow: {
        soft: "0 6px 24px rgba(15, 23, 42, 0.06)",
        lift: "0 18px 50px rgba(15, 23, 42, 0.12)",
        primary: "0 8px 20px rgba(37, 99, 235, 0.28)",
      },
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          '"PingFang SC"',
          '"Hiragino Sans GB"',
          '"Microsoft YaHei"',
          '"Segoe UI"',
          "Roboto",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
};
