/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        darkBg: '#0b0e14',
        darkSidebar: '#0f131c',
        darkCard: '#141a24',
        darkCardHeader: '#1a2230',
        accentCyan: '#00f0ff',
        accentGreen: '#00e676',
        accentYellow: '#ffd600',
        accentOrange: '#ff9100',
        accentRed: '#ff1744',
        borderDark: '#222f3e',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['Fira Code', 'Courier New', 'monospace'],
      }
    },
  },
  plugins: [],
}
