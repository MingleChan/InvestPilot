/** Only the appearance setting is shared between workspaces; records are not. */
import { useSyncExternalStore } from 'react';
import {type Theme, themeKey as key, savedAppearance, initialAppearance} from './appearance';
let memory: Theme | null = null;
const subscribers = new Set<() => void>();
export function themeNow(): Theme { return memory || initialAppearance(); }
export function applyAppearance() {
  document.documentElement.dataset.theme = themeNow();
  subscribers.forEach(fn => fn());
}
/** Migrate only the appearance field of an already validated, pre-existing demo. */
export function seedDemoTheme(theme: Theme) {
  if (memory || savedAppearance()) return;
  memory = theme;
  try { localStorage.setItem(key, theme); } catch { /* This document only. */ }
  document.documentElement.dataset.theme = theme;
}
export function toggleAppearance() {
  const next = themeNow() === 'dark' ? 'light' : 'dark';
  memory = next;
  try { localStorage.setItem(key, next); } catch { /* Appearance stays session-only. */ }
  applyAppearance();
}
function subscribe(fn: () => void) { subscribers.add(fn); return () => { subscribers.delete(fn); }; }
export function useTheme() { return useSyncExternalStore(subscribe, themeNow); }
window.addEventListener('storage', event => {
  if (event.key === key || event.key === null) { memory = null; applyAppearance(); }
});
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyAppearance);
applyAppearance();
