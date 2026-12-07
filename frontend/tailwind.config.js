/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      // COMLB paper palette — shared with the one-page report (src/styles/report.css).
      colors: {
        desk: { DEFAULT: '#d9d4ca', 2: '#cfc8bb' },
        paper: { DEFAULT: '#fffdf8', 2: '#f7f3ea', 3: '#f0ebdf' },
        line: { DEFAULT: '#d5cfc2', 2: '#b9b2a4' },
        ink: { DEFAULT: '#1b1917', 2: '#2b2721', 3: '#3a352d' },
        muted: { DEFAULT: '#6b6356', 2: '#7a7264' },
        faint: '#8a8274',
        navy: { DEFAULT: '#14324d', 2: '#1d4a73', tint: '#e8edf1' },
        gold: { DEFAULT: '#c9a558', tint: '#f0e2c2', ink: '#6b4a0d' },
        success: { DEFAULT: '#1f5c3b', tint: '#e4efe7' },
        danger: { DEFAULT: '#962b2b', tint: '#f6e7e5' },
      },
      fontFamily: {
        sans: ['"Courier New"', 'Courier', 'monospace'],
        display: ['"Courier New"', 'Courier', 'monospace'],
        mono: ['"Courier New"', 'Courier', 'monospace'],
      },
      // Names must not collide with palette colors, or Tailwind also emits a
      // shadow-color utility of the same name that tints the shadow white.
      boxShadow: {
        sheet: '0 12px 28px rgba(30, 26, 20, 0.16)',
        'sheet-lg': '0 18px 40px rgba(30, 26, 20, 0.22)',
      },
    },
  },
  plugins: [],
}