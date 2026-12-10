import { useEffect, useState } from 'react';
import Tabs from './Tabs';

const svg = { viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true };
const Sun = () => (
  <svg {...svg}><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" /></svg>
);
const Moon = () => <svg {...svg}><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" /></svg>;
const Monitor = () => <svg {...svg}><rect x="2" y="3" width="20" height="14" rx="2" /><path d="M8 21h8M12 17v4" /></svg>;

const options = [
  { value: 'light', icon: <Sun />, 'aria-label': 'Light theme' },
  { value: 'system', icon: <Monitor />, 'aria-label': 'Match system theme' },
  { value: 'dark', icon: <Moon />, 'aria-label': 'Dark theme' },
];

// Mirrors the pre-paint script in index.html, which reads the same 'theme' key.
function useTheme() {
  const [theme, setTheme] = useState(() => localStorage.getItem('theme') || 'system');
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const apply = () =>
      document.documentElement.classList.toggle('dark', theme === 'dark' || (theme === 'system' && mq.matches));
    apply();
    localStorage.setItem('theme', theme);
    if (theme !== 'system') return;
    mq.addEventListener('change', apply);
    return () => mq.removeEventListener('change', apply);
  }, [theme]);
  return [theme, setTheme];
}

export default function ThemeToggle() {
  const [theme, setTheme] = useTheme();
  return <Tabs aria-label="Colour theme" size="sm" options={options} value={theme} onValueChange={setTheme} />;
}
