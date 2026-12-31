/** Also bundled into the pre-paint head script. Never reads financial records. */
export type Theme = 'light' | 'dark';
export const themeKey = 'investpilot.theme';
const valid = (value: string | null): Theme | null => value === 'light' || value === 'dark' ? value : null;
export function savedAppearance() {
  try { return valid(localStorage.getItem(themeKey)) || valid(localStorage.getItem('investpilot-r2-theme')); }
  catch { return null; }
}
export function initialAppearance(): Theme {
  return savedAppearance() || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
}
