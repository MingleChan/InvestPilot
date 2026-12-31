/** The browser only calls same-origin business endpoints. */
export type Workspace = 'data' | 'assets' | 'research' | 'funds' | 'monitor' | 'lab' | 'strategies' | 'review';
export const apiBase = (workspace: Workspace): string => '/api/' + workspace + '/';
