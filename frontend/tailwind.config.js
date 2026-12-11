/** @type {import('tailwindcss').Config} */

// PocketPulse görsel kimliği
// - "slate": hafif yeşilimsi gri nötr tonlar (banknot kâğıdı / defter hissi)
// - "brand": petrol mavisi (ana renk: menü, butonlar, bağlantılar)
// - "saffron": safran sarısı (yalnızca canlılık / nabız vurgusu için, idareli)
// - "emerald" / "red": kazanç ve kayıp (yalnızca anlamlı sayılar için)
const v = (name) => `rgb(var(--c-${name}) / <alpha-value>)`;
const scale = (name) => Object.fromEntries([50, 100, 200, 300, 400, 500, 600, 700, 800, 900].map((k) => [k, v(`${name}-${k}`)]));

export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        // Nötr, kazanç (emerald), kayıp (red) ve vurgu (saffron) tonları CSS değişkenidir:
        // açık / koyu temada index.css içindeki değerler kullanılır.
        slate: scale('slate'),
        emerald: scale('emerald'),
        red: scale('red'),
        saffron: scale('saffron'),
        surface: v('surface'),            // kartların zemini (açık: beyaz, koyu: koyu yeşilimsi gri)
        accent: { DEFAULT: v('accent'), soft: v('accent-soft'), line: v('accent-line') },
        ink: '#16201D',                   // her iki temada da koyu kalan katman (perde, ipucu kutusu)
        brand: {
          50: '#EAF3F4', 100: '#CFE3E6', 200: '#A3C9CF', 300: '#6FA7B0', 400: '#3F8590',
          500: '#1D6774', 600: '#0F5562', 700: '#0C4652', 800: '#0B3943', 900: '#0A2F37',
        },
      },
      fontFamily: {
        sans: ['"IBM Plex Sans"', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        figure: ['"IBM Plex Sans Condensed"', '"IBM Plex Sans"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      fontSize: {
        hero: ['3.25rem', { lineHeight: '1', letterSpacing: '-0.02em' }],
      },
      borderRadius: {
        panel: '14px',
      },
    },
  },
  plugins: [],
};
