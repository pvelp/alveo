"use strict";

// Runs only in the independent browser container. No filesystem-backed site,
// project modules, server, test configuration or owner browser profile.
const fs = require("node:fs");
const { setTimeout: delay } = require("node:timers/promises");
const { chromium } = require("playwright-core");
const origin = "https://alveo.invalid";
const types = {
  html: "text/html; charset=utf-8", js: "text/javascript", mjs: "text/javascript",
  css: "text/css", txt: "text/x-component", json: "application/json",
  svg: "image/svg+xml", png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg",
  ico: "image/x-icon", webp: "image/webp", avif: "image/avif", gif: "image/gif",
  woff: "font/woff", woff2: "font/woff2", ttf: "font/ttf",
  xml: "application/xml", webmanifest: "application/manifest+json",
};
const headers = {
  "x-content-type-options": "nosniff",
  "content-security-policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; " +
    "style-src 'self' 'unsafe-inline'; worker-src 'none'; frame-src 'none'; " +
    "object-src 'none'; base-uri 'self'; form-action 'self'",
};

function snapshot(assets) {
  const site = new Map();
  let remaining = 8 * 1024 * 1024;
  for (const [name, encoded] of Object.entries(assets)) {
    const extension = name.slice(name.lastIndexOf(".") + 1);
    if (site.size >= 512 || name.length > 512 || !name.includes(".") ||
        !Object.hasOwn(types, extension) || typeof encoded !== "string" ||
        name.split("/").some(part => !/^[a-zA-Z0-9_@.~-]+$/.test(part) ||
          part === "." || part === "..")) throw Error();
    const body = Buffer.from(encoded, "base64");
    remaining -= body.length;
    if (remaining < 0 || body.toString("base64") !== encoded) throw Error();
    site.set("/" + name, { body, contentType: types[extension], headers });
  }
  if (!site.has("/index.html")) throw Error();
  return site;
}

function lookup(site, request) {
  const url = new URL(request.url());
  if (request.method() !== "GET" || url.origin !== origin || url.username || url.password) {
    return;
  }
  const path = url.pathname;
  if (path.endsWith("/")) return site.get(path + "index.html");
  return site.get(path) || site.get(path + ".html") || site.get(path + "/index.html");
}

async function observe(context, site, steps, frames) {
  let failed = false;
  const fail = () => { failed = true; };
  await context.route("**/*", route => {
    const asset = lookup(site, route.request());
    if (asset) return route.fulfill(asset);
    fail();
    return route.abort();
  });
  await context.routeWebSocket("**/*", socket => {
    fail();
    return socket.close();
  });
  const page = await context.newPage();
  const session = await context.newCDPSession(page);
  context.on("page", fail);
  context.on("requestfailed", fail);
  context.on("serviceworker", fail);
  page.on("pageerror", fail);
  page.on("worker", fail);
  page.on("websocket", fail);
  page.on("download", fail);
  page.on("console", message => {
    if (message.type() === "error" || message.text().includes("Service Worker registration blocked")) {
      fail();
    }
  });
  page.on("framenavigated", frame => {
    if (frame !== page.mainFrame() || !frame.url().startsWith(origin + "/")) fail();
  });
  page.setDefaultTimeout(2000);
  page.setDefaultNavigationTimeout(5000);
  let crashed = false;
  page.on("crash", () => { crashed = true; });
  for (const [index, step] of steps.entries()) {
    try {
      await perform(page, step);
      if (index === steps.length - 1) {
        // A hydrated page can already be network-idle when the last input
        // schedules a render, fetch or exception. Observe those before measuring.
        await delay(250);
        await page.waitForLoadState("networkidle");
        // A transient success can disappear as the page settles. Only repeat
        // the final assertion, never an input or a navigation.
        if (step.text || step.visible || step.url) await perform(page, step);
      }
    } catch (error) {
      if (crashed || page.isClosed() || !context.browser().isConnected()) throw error;
      return false;
    }
    // Measure the browser's layout independently of page scripts and check
    // intermediate states too (a later navigation could hide overflow).
    const metrics = await session.send("Page.getLayoutMetrics");
    // Mobile Chromium can widen its layout viewport to fit overflowing content.
    if (metrics.cssContentSize.width > page.viewportSize().width) fail();
    if (failed) return false;
  }
  if (frames && !failed) {
    const png = await page.screenshot({ type: "png", fullPage: false, scale: "css" });
    const size = Buffer.alloc(4);
    size.writeUInt32BE(png.length);
    frames.push(size, png);
  }
  if (crashed || page.isClosed()) throw Error();
  return !failed;
}

async function perform(page, step) {
  if (step.goto) {
    // Let static imports, hydration and in-flight requests finish before input.
    await page.goto(origin + step.goto, { waitUntil: "networkidle" });
  } else if (step.url) {
    await page.waitForURL(url => url.href === origin + step.url, { timeout: 2000 });
  } else if (step.visible) {
    await page.locator("css=" + step.visible).waitFor({ state: "visible" });
  } else if (step.text) {
    const locator = page.locator("css=" + step.text);
    await locator.waitFor({ state: "visible" });
    const deadline = Date.now() + 2000;
    while (!(await locator.innerText()).includes(step.value)) {
      if (Date.now() >= deadline) throw Error();
      await delay(50);
    }
  } else if (step.click) {
    await page.locator("css=" + step.click).click();
  } else if (step.scroll) {
    await page.locator("css=" + step.scroll).scrollIntoViewIfNeeded();
  } else if (step.fill) {
    await page.locator("css=" + step.fill).fill(step.value);
  } else if (step.press) {
    await page.locator("css=" + step.press).press(step.value);
  } else throw Error();
}

async function main() {
  if (process.cwd() !== "/tmp" || !process.getuid()) throw Error();
  const { assets, scenarios, capture } = JSON.parse(fs.readFileSync(0, "utf8"));
  const site = snapshot(assets);
  const cases = Object.values(scenarios);
  if (capture && cases.length !== 1) throw Error();
  const frames = capture === true ? [] : null;
  // The host checks the full declarative grammar before either container starts.
  if (!cases.length || cases.some(steps => !Array.isArray(steps) ||
      !steps[0]?.goto || !steps.some(step => step.text || step.visible || step.url))) throw Error();
  let ok = true;
  let count = 0;
  const browser = await chromium.launch({ headless: true });
  try {
    for (const steps of cases) {
      for (const isMobile of [false, true]) {
        const viewport = isMobile ? { width: 390, height: 844 } : { width: 1280, height: 800 };
        for (const reducedMotion of ["no-preference", "reduce"]) {
          const context = await browser.newContext({
            viewport, isMobile, hasTouch: isMobile, reducedMotion,
            serviceWorkers: "block", acceptDownloads: false,
          });
          try {
            if (!await observe(context, site, steps, frames)) ok = false;
            count++;
          } finally {
            await context.close();
          }
        }
      }
    }
    if (!browser.isConnected()) throw Error();
  } finally {
    await browser.close();
  }
  process.stdout.write((ok ? "passed " : "failed ") + count + "\n");
  if (ok && frames) process.stdout.write(Buffer.concat(frames));
}

main().catch(() => { process.exitCode = 1; });
