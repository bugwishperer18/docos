const baseUrl = process.env.DOCOS_BROWSER_SMOKE_URL || "http://127.0.0.1:5001";

const { chromium } = await import("playwright");

async function waitForServer(page) {
  for (let attempt = 0; attempt < 30; attempt += 1) {
    try {
      const response = await page.goto(`${baseUrl}/health`, { waitUntil: "domcontentloaded", timeout: 2000 });
      if (response?.ok()) return;
    } catch (_error) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
  }
  throw new Error(`DocOS server did not become ready at ${baseUrl}`);
}

const launchOptions = {};
if (process.env.DOCOS_PLAYWRIGHT_CHANNEL) {
  launchOptions.channel = process.env.DOCOS_PLAYWRIGHT_CHANNEL;
}
if (process.env.DOCOS_PLAYWRIGHT_EXECUTABLE) {
  launchOptions.executablePath = process.env.DOCOS_PLAYWRIGHT_EXECUTABLE;
}

const browser = await chromium.launch(launchOptions);
const page = await browser.newPage({ viewport: { width: 1280, height: 860 } });
const browserSecurityErrors = [];
page.on("console", (message) => {
  if (/content security policy|violates the following content security/i.test(message.text())) {
    browserSecurityErrors.push(message.text());
  }
});
page.on("pageerror", (error) => browserSecurityErrors.push(error.message));

try {
  await waitForServer(page);

  await page.goto(baseUrl, { waitUntil: "domcontentloaded" });
  const siteIcons = await page.locator('head link[rel~="icon"], head link[rel="apple-touch-icon"]').count();
  if (siteIcons < 4) throw new Error(`Expected browser-compatible site icons, found ${siteIcons}`);
  const faviconResponse = await page.request.get(`${baseUrl}/favicon.ico`);
  if (!faviconResponse.ok() || !faviconResponse.headers()["content-type"]?.startsWith("image/vnd.microsoft.icon")) {
    throw new Error("The legacy favicon endpoint is not serving an ICO image");
  }
  await page.getByRole("heading", { name: "Pick a job for your PDF" }).waitFor();
  await page.getByRole("button", { name: "Search all tools" }).click();
  await page.getByPlaceholder("Search tools and actions").fill("compress");
  await page.getByRole("option", { name: /Compress/i }).waitFor();
  await page.getByRole("button", { name: "Close tool search" }).click();
  await page.getByRole("button", { name: "Toggle dark mode" }).click();
  await page.waitForFunction(() => document.documentElement.dataset.theme === "dark");
  await page.getByRole("button", { name: "Toggle dark mode" }).click();
  await page.waitForFunction(() => document.documentElement.dataset.theme === "light");

  await page.goto(`${baseUrl}/compress-pdf`, { waitUntil: "domcontentloaded" });
  const targetSize = page.getByLabel("Target size");
  const targetUnit = page.getByLabel("Unit");
  await targetSize.fill("8");
  if ((await targetSize.getAttribute("min")) !== "0.04") throw new Error("MB target minimum is incorrect");
  await targetUnit.selectOption("KB");
  if ((await targetSize.getAttribute("min")) !== "40") throw new Error("KB target minimum is incorrect");
  await targetUnit.selectOption("MB");

  await page.goto(baseUrl, { waitUntil: "domcontentloaded" });
  await page.getByPlaceholder(/find a tool/i).fill("redact");
  await page.getByRole("link", { name: /^Redact$/i }).first().click();
  await page.waitForURL(/redact-pdf/);
  await page.getByRole("heading", { name: "Redact a PDF" }).waitFor();
  await page.getByRole("button", { name: /try sample pdf/i }).click();
  await page.getByText(/preview ready/i).waitFor({ timeout: 15000 });

  await page.goto(`${baseUrl}/crop-pdf`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: /try sample pdf/i }).click();
  await page.getByText(/preview ready/i).waitFor({ timeout: 15000 });
  await page.locator("[data-crop-canvas]").click({ position: { x: 80, y: 80 } });

  await page.goto(`${baseUrl}/split-pdf`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: /try sample pdf/i }).click();
  await page.getByText(/preview ready/i).waitFor({ timeout: 15000 });
  await page.locator("[data-page-grid] .page-thumb").first().click();

  // The browser tools must work with the network off, and must not send the file anywhere.
  const uploads = [];
  page.on("request", (request) => {
    if (request.method() === "POST") uploads.push(request.url());
  });
  const samplePdf = await (await page.request.get(`${baseUrl}/samples/basic.pdf`)).body();
  const sample = { name: "sample.pdf", mimeType: "application/pdf", buffer: samplePdf };
  for (const [path, input, files] of [
    ["join", "#join-pdfs", [sample, { ...sample, name: "second.pdf" }]],
    ["split-pdf", 'input[name="pdf"]', sample],
    ["rotate-pdf", 'input[name="pdf"]', sample],
    ["organize-pdf", 'input[name="pdf"]', sample],
  ]) {
    await page.goto(`${baseUrl}/${path}`, { waitUntil: "networkidle" });
    await page.context().setOffline(true);
    await page.locator(input).setInputFiles(files);
    if (path !== "join") {
      await page.getByText(/preview ready/i).waitFor({ timeout: 15000 });
      await page.locator("[data-page-grid]").scrollIntoViewIfNeeded();
      await page.locator('[data-page-grid] img[src^="blob:"]').first().waitFor({ timeout: 15000 });
    }
    const [download] = await Promise.all([
      page.waitForEvent("download", { timeout: 15000 }),
      page.locator('form[data-local-tool] button[type="submit"]').click(),
    ]);
    const extension = path === "split-pdf" ? ".zip" : ".pdf";
    if (!download.suggestedFilename().endsWith(extension)) throw new Error(`${path} saved ${download.suggestedFilename()}`);
    await page.context().setOffline(false);
  }
  if (uploads.length) throw new Error(`Browser tools sent requests: ${uploads.join(", ")}`);

  await page.goto(`${baseUrl}/sign-pdf`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: /try sample pdf/i }).click();
  await page.getByText(/preview ready/i).waitFor({ timeout: 15000 });
  await page.locator("[data-overlay-canvas]").click({ position: { x: 120, y: 120 } });

  // Redact with its starting settings and a box dragged past the corner of the page.
  await page.goto(`${baseUrl}/redact-pdf`, { waitUntil: "domcontentloaded" });
  await page.locator('input[name="pdf"]').setInputFiles(sample);
  await page.getByText(/preview ready/i).waitFor({ timeout: 15000 });
  const sheet = page.locator("[data-redact-page]").first();
  await sheet.evaluate((element) => element.scrollIntoView({ block: "end" }));
  const edges = await sheet.boundingBox();
  await page.mouse.move(edges.x + edges.width - 60, edges.y + edges.height - 60);
  await page.mouse.down();
  await page.mouse.move(edges.x + edges.width + 20, edges.y + edges.height + 20, { steps: 3 });
  await page.mouse.up();
  const [redacted] = await Promise.all([
    page.waitForEvent("download", { timeout: 15000 }),
    page.locator("#redact-submit").click(),
  ]);
  if (!redacted.suggestedFilename().endsWith(".pdf")) throw new Error(`Redact saved ${redacted.suggestedFilename()}`);

  await page.goto(`${baseUrl}/batch`, { waitUntil: "domcontentloaded" });
  await page.getByRole("link", { name: /^Lock$/i }).first().click();
  await page.locator("#batch-lock").waitFor({ state: "visible" });
  // A public host shows the Pro page, and locks Batch once the free offer is over. A copy people run for themselves does neither.
  const { tools } = await (await page.request.get(`${baseUrl}/api/tools`)).json();
  const limited = tools.some((tool) => tool.slug === "/pro");
  const offered = Boolean(await page.locator("[data-batch-offer]").count());
  const listed = tools.some((tool) => tool.slug === "/batch");
  const batchLinks = await page.locator('.topbar a[href="/batch"], .site-footer a[href="/batch"]').count();
  if (batchLinks !== (listed ? 2 : 0)) throw new Error(`Batch is ${listed ? "" : "not "}listed, but ${batchLinks} links lead to it`);
  if (limited && !offered) {
    await page.locator("#batch-lock").getByText(/Activate DocOS Pro/i).waitFor();
  } else {
    if (!limited && (offered || await page.locator("[data-pro-gate], [data-usage-meter], .site-footer a[href='/pro']").count())) {
      throw new Error("A copy without limits still mentions Pro, an offer or a daily limit");
    }
    await page.locator('#batch-lock input[type="file"]').setInputFiles(sample);
    await page.locator('#batch-lock button[type="submit"]:enabled').waitFor();
  }
  const { engines } = await (await page.request.get(`${baseUrl}/health`)).json();
  const ocrLinks = await page.getByRole("link", { name: /^OCR$/i }).count();
  if (Boolean(ocrLinks) !== engines.ocr) throw new Error(`Batch shows ${ocrLinks} OCR links, but OCR installed is ${engines.ocr}`);

  // No page may be wider than a phone, and presets must come after the main action.
  for (const path of ["/", "/privacy", ...tools.map((tool) => tool.slug)]) {
    const response = await page.goto(`${baseUrl}${path}`, { waitUntil: "load" });
    if (!response.ok()) throw new Error(`${path} returned ${response.status()}`);
    for (const width of [390, 320]) {
      await page.setViewportSize({ width, height: 844 });
      const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (extra > 0) throw new Error(`${path} is ${extra}px too wide on a ${width}px screen`);
    }
    // A browser refuses to send a form whose starting values break its own limits, sometimes without a message.
    const refused = await page.evaluate(() => [...document.querySelectorAll("input, select, textarea")]
      .filter((field) => !field.validity.valid && !field.validity.valueMissing)
      .map((field) => `${field.name}=${field.value}`));
    if (refused.length) throw new Error(`${path} starts with values its form refuses: ${refused.join(", ")}`);
    const presetFirst = await page.evaluate(() => {
      const preset = document.querySelector("[data-preset-root]");
      const action = preset?.closest("form").querySelector('button[type="submit"]');
      return Boolean(preset && preset.compareDocumentPosition(action) & Node.DOCUMENT_POSITION_FOLLOWING);
    });
    if (presetFirst) throw new Error(`${path} shows presets before its main action`);
  }

  if (limited) {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`${baseUrl}/pro`, { waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: /DocOS Pro/i }).waitFor();
    if (await page.getByRole("button", { name: /Start secure checkout/i }).count()) throw new Error("Checkout is offered while payments are off");
    await page.getByRole("button", { name: /Send recovery link/i }).waitFor();

    await page.setViewportSize({ width: 1280, height: 860 });
    await page.goto(`${baseUrl}/pro#checkout=success&session_id=cs_test_browser`, { waitUntil: "domcontentloaded" });
    await page.reload({ waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: /Activate Pro in this browser/i }).waitFor();
    await page.getByText(/Enter the email used at checkout/i).waitFor();
    await page.goto(`${baseUrl}/pro#checkout=cancelled`, { waitUntil: "domcontentloaded" });
    await page.reload({ waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: /Checkout was cancelled/i }).waitFor();

    await page.evaluate(() => {
      localStorage.setItem("docos:pro", "active");
      localStorage.setItem("docos:entitlement", "browser-smoke-token");
    });
    await page.goto(`${baseUrl}/pro`, { waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: /Manage billing/i }).waitFor();
  }

  await page.goto(`${baseUrl}/admin/login`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: /Admin sign in/i }).waitFor();
  await page.getByLabel(/Admin token/i).waitFor();
  if (browserSecurityErrors.length) {
    throw new Error(`Browser security errors:\n${browserSecurityErrors.join("\n")}`);
  }
} finally {
  await browser.close();
}

console.log("Browser smoke passed.");
