/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        crimson: "#DC143C",
        midnight: "#09090B",
        wineash: "#59434D",
      },
      fontFamily: {
        heading: ["Montserrat", "sans-serif"],
        sans: ['"Open Sans"', "sans-serif"],
      },
    },
  },
  plugins: [],
};
