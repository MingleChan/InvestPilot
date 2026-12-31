// A user may point a portable ledger at dist/. Rebuilding must never erase it.
import fs from 'node:fs/promises';
import path from 'node:path';
export async function protectExistingDist(directory, stage, generated) {
  let stats;
  try { stats = await fs.lstat(directory); }
  catch (err) { if (err.code === 'ENOENT') return; throw err; }
  const refuse = () => { throw new Error('INVESTPILOT_UNMANAGED_DIST: back up and move personal files outside dist before rebuilding; nothing was replaced.'); };
  if (!stats.isDirectory() || stats.isSymbolicLink()) refuse();
  const harmless = new Set(['.DS_Store', 'desktop.ini', 'Thumbs.db']);
  for (const item of await fs.readdir(directory, {withFileTypes:true})) {
    if (!item.isFile()) refuse();
    if (generated.has(item.name)) continue;
    if (!harmless.has(item.name)) refuse();
    await fs.copyFile(path.join(directory,item.name), path.join(stage,item.name));
  }
}
