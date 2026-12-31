import * as esbuild from "esbuild";
import fs from "node:fs/promises";
import { createHash } from "node:crypto";
import path from "node:path";
import { protectExistingDist } from "./protect-dist.mjs";
// Build off to the side: a failed compiler must not destroy the last usable UI.
const stage = await fs.mkdtemp(".frontend-stage-");
const out = (name) => path.join(stage, name);
try {
await esbuild.build({
  entryPoints: ["frontend/src/workspaces/demo/main.tsx"],
  bundle: true,
  outfile: out("app.js"),
  jsx: "automatic",
  minify: true,
  legalComments: "eof",
  define: { "process.env.NODE_ENV": '"production"' },
  target: ["chrome95", "safari16"],
  charset: "utf8",
});
const script = await fs.readFile(out("app.js"), "utf8"),
  css = await fs.readFile(out("app.css"), "utf8");
const themeBoot = await esbuild.build({
  stdin: { contents: "import { initialAppearance } from './frontend/src/shared/appearance'; document.documentElement.dataset.theme = initialAppearance();", resolveDir: process.cwd() },
  bundle:true, write:false, minify:true, target:["chrome95","safari16"],
});
const prepaint = "<script>" + themeBoot.outputFiles[0].text + "</script>";
const document = (solo) =>
  '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="color-scheme" content="light dark"><title>InvestPilot · 投资研究台</title>' + prepaint +
  (solo
    ? "<style>" + css + "</style>"
    : '<link rel="stylesheet" href="app.css">') +
  '</head><body><div id="root"></div><noscript>本地交互原型需要启用 JavaScript。</noscript>' +
  (solo
    ? "<script>" + script.replace(/<\/script/gi, "<\\/script") + "</script>"
    : '<script src="app.js" defer></script>') +
  "</body></html>";
const notices = await fs.readFile("THIRD_PARTY_NOTICES.txt", "utf8");
await fs.writeFile(out("THIRD_PARTY_NOTICES.txt"), notices);
await fs.writeFile(out("index.html"), document(false));
await fs.writeFile(
  out("InvestPilot.html"),
  document(true) +
    "\n<!-- Third-party notices\n" +
    notices.replaceAll("--", "—") +
    "\n-->",
);

const views = {
  data: "数据工作台", assets: "我的资产", research: "股票研究", funds: "基金研究",
  monitor: "监控与简报", lab: "证据化研究", strategies: "策略与回测", review: "决策与复盘",
};
for (const [name, title] of Object.entries(views)) {
  await esbuild.build({
    entryPoints: [`frontend/src/workspaces/${name}/main.tsx`], bundle: true,
    outfile: out(`${name}.js`), jsx: "automatic", minify: true, legalComments: "eof",
    target: ["chrome95", "safari16"], charset: "utf8", define: {"process.env.NODE_ENV": '"production"'},
  });
  const manifest = name === "review"
    ? '<link rel="manifest" href="/manifest.webmanifest"><link rel="icon" href="/investpilot-icon.svg"><meta name="theme-color" content="#115846">' : '';
  await fs.writeFile(out(`${name}.html`), `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="color-scheme" content="light dark">${prepaint}${manifest}<title>InvestPilot · ${title}</title><link rel="stylesheet" href="/static/${name}.css"></head><body><div id="root"></div><noscript>本地工作区需要 JavaScript。</noscript><script defer src="/static/${name}.js"></script></body></html>`);
}
for (const file of ["evidence.json","holdings.csv"]) await fs.copyFile(`templates/${file}`, out(`${file}`));
for (const file of ["manifest.webmanifest","investpilot-icon.svg"]) await fs.copyFile(`frontend/public/${file}`, out(`${file}`));
async function tree(dir) {
  const result=[];
  for (const entry of await fs.readdir(dir, {withFileTypes:true})) {
    const file=dir+'/'+entry.name;
    if (entry.isDirectory()) result.push(...await tree(file));
    else if (entry.isFile()) result.push(file);
  }
  return result;
}
const inputs={},outputs={};
const sha=(data)=>createHash('sha256').update(data).digest('hex');
for(const file of ['package.json','package-lock.json','tools/build-frontend.mjs','tools/protect-dist.mjs','tsconfig.json','THIRD_PARTY_NOTICES.txt',...await tree('frontend'),...await tree('templates')]) {
  // Source SHA is invariant under ordinary Git Windows line-ending conversion.
  const data=await fs.readFile(file);
  inputs[file]=sha(Buffer.from(data.toString('latin1').replaceAll('\r\n','\n'),'latin1'));
}
for(const file of await fs.readdir(stage)) outputs[file]=sha(await fs.readFile(out(file)));
await fs.writeFile(out('build-manifest.json'), JSON.stringify({schema:1,inputs,outputs},null,2)+'\n');
await protectExistingDist("dist", stage, new Set([...Object.keys(outputs),"build-manifest.json"]));
const backup=await fs.mkdtemp(".frontend-backup-");
let previous=false;
try {
  try {await fs.rename("dist",path.join(backup,"dist"));previous=true;}
  catch(e) {if(e.code!=="ENOENT")throw e;}
  try {await fs.rename(stage,"dist");}
  catch(e) {if(previous)await fs.rename(path.join(backup,"dist"),"dist");throw e;}
  await fs.rm(backup,{recursive:true});
} catch(e) {console.error("If present, the previous frontend is under",backup); throw e;}
console.log("Built nine local workspaces and the standalone fictional demo.");
} finally {await fs.rm(stage,{recursive:true,force:true});}
