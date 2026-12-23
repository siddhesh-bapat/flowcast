/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#EDF1F2",
        panel: "#FFFFFF",
        ink: "#14232B",
        muted: "#5B6B73",
        line: "#D7DEE1",
        cash: "#0E7C66",
        forecast: "#5B5BD6",
        risk: "#D97E00",
        danger: "#C8401F",
      },
      fontFamily: {
        display: ["Archivo", "system-ui", "sans-serif"],
        body: ["Public Sans", "system-ui", "sans-serif"],
        data: ["Spline Sans Mono", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};
