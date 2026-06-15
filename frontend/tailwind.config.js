/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        "primary": "#53e076",
        "on-primary": "#003914",
        "primary-container": "#1db954",
        "on-primary-container": "#004118",
        "secondary": "#ffb4a8",
        "on-secondary": "#690100",
        "secondary-container": "#ff5540",
        "on-secondary-container": "#5c0000",
        "tertiary": "#ffb3b3",
        "on-tertiary": "#680114",
        "tertiary-container": "#ff767b",
        "on-tertiary-container": "#730a1b",
        "background": "#0e150e",
        "on-background": "#dde5d9",
        "surface": "#0e150e",
        "surface-dim": "#0e150e",
        "surface-bright": "#333b33",
        "surface-container-lowest": "#091009",
        "surface-container-low": "#161d16",
        "surface-container": "#1a211a",
        "surface-container-high": "#242c24",
        "surface-container-highest": "#2f372e",
        "on-surface": "#dde5d9",
        "on-surface-variant": "#bccbb9",
        "outline": "#869585",
        "outline-variant": "#3d4a3d",
        "error": "#ffb4ab",
        "on-error": "#690005",
        "error-container": "#93000a",
        "on-error-container": "#ffdad6",
      },
      borderRadius: {
        "DEFAULT": "0.125rem",
        "lg": "0.25rem",
        "xl": "0.5rem",
        "full": "9999px"
      },
      spacing: {
        "gutter": "24px",
        "stack-lg": "32px",
        "margin-mobile": "16px",
        "stack-sm": "8px",
        "container-max": "1200px",
        "section-gap": "80px",
        "base": "4px",
        "stack-md": "16px"
      },
      fontFamily: {
        "sans": ["Geist", "sans-serif"],
        "mono": ["JetBrains Mono", "monospace"],
      }
    },
  },
  plugins: [],
}
