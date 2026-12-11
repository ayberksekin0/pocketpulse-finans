import { createContext, useCallback, useContext, useEffect, useState } from 'react';

// Açık / koyu tema. Tercih tarayıcıda saklanır; hiç seçilmediyse işletim sisteminin ayarı kullanılır.
const ThemeContext = createContext({ theme: 'light', toggle: () => {} });

function initial() {
  if (typeof document !== 'undefined' && document.documentElement.classList.contains('dark')) return 'dark';
  return 'light';
}

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(initial);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#0E1513' : '#0F5562');
  }, [theme]);

  const toggle = useCallback(() => {
    setTheme((t) => {
      const next = t === 'dark' ? 'light' : 'dark';
      try { localStorage.setItem('pp-theme', next); } catch { /* gizli sekme vb. */ }
      return next;
    });
  }, []);

  return <ThemeContext.Provider value={{ theme, toggle }}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  return useContext(ThemeContext);
}

/** Grafik kütüphanelerine (SVG özniteliklerine) verilecek, temaya uygun renkler */
export function useChartColors() {
  const { theme } = useTheme();
  const dark = theme === 'dark';
  return {
    grid: dark ? '#24302C' : '#DCE2DF',
    tick: dark ? '#8C9994' : '#66736E',
    gain: dark ? '#5CC48E' : '#1F7F50',
    loss: dark ? '#E8887A' : '#B23D2E',
    ink: dark ? '#EEF2F0' : '#16201D',
    surface: dark ? '#141C19' : '#FFFFFF',
    muted: dark ? '#5D6B66' : '#95A19C',
  };
}
