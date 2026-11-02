/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: { 950: '#0a0908', 900: '#100e0c', 800: '#17130f', 700: '#1f1a15', 600: '#2c251d', 500: '#3a3126' },
        cream: { 50: '#fbf7f1', 100: '#f3ebe0', 200: '#d8cebf', 300: '#b2a695', 400: '#8b7f70' },
        copper: { 200: '#f6d2b3', 300: '#f0b98c', 400: '#e49d6b', 500: '#cf7f4c', 600: '#a85f35', 700: '#7d4524' },
        sage: { 400: '#8cc4a0', 500: '#5fa07a' },
      },
      fontFamily: {
        display: ['"Instrument Serif"', 'Georgia', 'serif'],
        sans: ['"Hanken Grotesk"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        lift: '0 1px 0 0 rgba(255,235,215,0.06) inset, 0 24px 60px -24px rgba(0,0,0,0.8)',
        copper: '0 10px 30px -10px rgba(207,127,76,0.55)',
      },
    },
  },
  plugins: [],
};
