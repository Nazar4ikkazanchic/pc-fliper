/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#0B0F19',
        panel: '#111827',
        panel2: '#0E1524',
        edge: '#1F2937',
        mint: '#10B981',
        gold: '#F5C044',
        amberx: '#F59E0B',
        danger: '#EF4444',
        muted: '#6B7280',
        soft: '#9CA3AF',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
    },
  },
  plugins: [],
}
