import * as esbuild from "esbuild";
import fs from "node:fs/promises";
await fs.mkdir("dist", { recursive: true });
await esbuild.build({
  entryPoints: ["frontend/src/workspaces/demo/main.tsx"],
  bundle: true,
  outfile: "dist/app.js",
  jsx: "automatic",
  minify: true,
  legalComments: "eof",
  define: { "process.env.NODE_ENV": '"production"' },
  target: ["chrome95", "safari16"],
  charset: "utf8",
});
const script = await fs.readFile("dist/app.js", "utf8"),
  css = await fs.readFile("dist/app.css", "utf8");
const document = (solo) =>
  '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="color-scheme" content="light dark"><title>InvestPilot · 投资领航员</title>' +
  (solo
    ? "<style>" + css + "</style>"
    : '<link rel="stylesheet" href="app.css">') +
  '</head><body><div id="root"></div><noscript>本地交互原型需要启用 JavaScript。</noscript>' +
  (solo
    ? "<script>" + script.replace(/<\/script/gi, "<\\/script") + "</script>"
    : '<script src="app.js" defer></script>') +
  "</body></html>";
const notices = await fs.readFile("THIRD_PARTY_NOTICES.txt", "utf8");
await fs.writeFile("dist/THIRD_PARTY_NOTICES.txt", notices);
await fs.writeFile("dist/index.html", document(false));
await fs.writeFile(
  "dist/InvestPilot.html",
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
    outfile: `dist/${name}.js`, jsx: "automatic", minify: true, legalComments: "eof",
    target: ["chrome95", "safari16"], charset: "utf8", define: {"process.env.NODE_ENV": '"production"'},
  });
  const manifest = name === "review"
    ? '<link rel="manifest" href="/manifest.webmanifest"><link rel="icon" href="/investpilot-icon.svg"><meta name="theme-color" content="#115846">' : '';
  await fs.writeFile(`dist/${name}.html`, `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="color-scheme" content="light dark">${manifest}<title>InvestPilot · ${title}</title><link rel="stylesheet" href="/static/${name}.css"></head><body><div id="root"></div><noscript>本地工作区需要 JavaScript。</noscript><script defer src="/static/${name}.js"></script></body></html>`);
}
for (const file of ["evidence.json","holdings.csv"]) await fs.copyFile(`templates/${file}`, `dist/${file}`);
for (const file of ["manifest.webmanifest","investpilot-icon.svg"]) await fs.copyFile(`frontend/public/${file}`, `dist/${file}`);
console.log("Built nine local workspaces and the standalone fictional demo.");
