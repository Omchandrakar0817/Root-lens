const fs = require("fs");
const path = require("path");

const appDir = path.join(__dirname, "..", "app");
const sourceRoots = [appDir, path.join(__dirname, "..", "components")];

function routeFiles(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...routeFiles(full));
    else if (/^page\.tsx?$/.test(entry.name)) out.push(full);
  }
  return out;
}

function toRoute(file) {
  let rel = path.relative(appDir, path.dirname(file)).replace(/\\/g, "/");
  rel = rel.replace(/\([^/]+\)\//g, "").replace(/\([^/]+\)$/g, "");
  rel = rel.replace(/\[\[...([^\]]+)\]\]/g, ":$1").replace(/\[([^\]]+)\]/g, ":$1");
  return "/" + rel.split("/").filter(Boolean).join("/");
}

const routeSet = new Set(routeFiles(appDir).map((file) => {
  const route = toRoute(file);
  return route === "/" ? "/" : route.replace(/\/+$/, "");
}));

function sourceFiles(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...sourceFiles(full));
    else if (/\.(tsx?|jsx?)$/.test(entry.name)) out.push(full);
  }
  return out;
}

function matchesRoute(target) {
  if (target === "/" || routeSet.has(target)) return true;
  for (const route of routeSet) {
    if (!route.includes(":")) continue;
    const pattern = "^" + route.split("/").map((part) => part.startsWith(":") ? "[^/]+" : part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("/") + "/?$";
    if (new RegExp(pattern).test(target)) return true;
  }
  return false;
}

const hrefPattern = /(?:href\s*=|router\.(?:push|replace)\s*\(|redirect\s*\()\s*["'`]([^"'`?#]+)[^"'`]*["'`]/g;
const missing = new Set();

for (const root of sourceRoots) {
  for (const file of sourceFiles(root)) {
    const text = fs.readFileSync(file, "utf8");
    let match;
    while ((match = hrefPattern.exec(text))) {
      const target = match[1];
      if (!target.startsWith("/")) continue;
      if (!matchesRoute(target)) missing.add(`${path.relative(path.join(__dirname, ".."), file)} -> ${target}`);
    }
  }
}

if (missing.size) {
  console.error("Broken internal route references:");
  for (const item of [...missing].sort()) console.error(`- ${item}`);
  process.exit(1);
}

console.log(`Checked ${routeSet.size} App Router routes. No broken static internal routes found.`);
