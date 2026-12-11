import { test, expect } from "@playwright/test";

test("an external agent can follow public documentation while business endpoints require a key", async ({
  request,
}) => {
  const index = await request.get("/llms.txt");
  expect(index.status()).toBe(200);
  expect(index.headers()["content-type"]).toContain("text/plain");
  const content = await index.text();
  expect(content).toContain("# ModelDock");
  const links = [...content.matchAll(/\]\((https?:\/\/[^)]+)\)/g)].map(
    (match) => match[1],
  );
  expect(links.length).toBeGreaterThan(5);
  for (const link of links) {
    const document = await request.get(link);
    expect(document.status(), link).toBe(200);
    expect(document.headers()["content-type"]).not.toContain("text/html");
  }
  const schema = await (await request.get("/ai-docs/openapi.json")).json();
  expect(
    Object.keys(schema.paths).every((path) => path.startsWith("/v1/")),
  ).toBeTruthy();
  expect(schema.components.schemas.VideoTaskParameters).toBeDefined();
  expect(schema.components.schemas.UserCreate).toBeUndefined();
  expect((await request.get("/v1/models")).status()).toBe(401);
  expect((await request.get("/v1/tasks")).status()).toBe(401);
  expect((await request.get("/ai-docs/.env")).status()).toBe(404);
});

test("documentation page copies a usable bilingual agent prompt and links to raw full context", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/documentation");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  const card = page.locator(".ai-documentation");
  await expect(
    card.getByRole("heading", { name: "让其他项目的 AI 接入" }),
  ).toBeVisible();
  await card
    .getByRole("button", { name: "复制 AI 接入提示词", exact: true })
    .click();
  let prompt = await page.evaluate(() => navigator.clipboard.readText());
  expect(prompt).toContain(new URL("/llms.txt", page.url()).href);
  expect(prompt).toContain("MODELDock_API_KEY");
  expect(prompt).toContain("不自动重试生成 POST");
  const popupPromise = page.waitForEvent("popup");
  await card.getByRole("link", { name: /完整 AI 文档/ }).click();
  const popup = await popupPromise;
  await expect(popup.locator("body")).toContainText(
    "## Deployed business OpenAPI",
  );
  await expect(popup.locator("body")).toContainText("TaskOutput");
  await popup.close();
  await page
    .getByRole("combobox", { name: "语言", exact: true })
    .press("ArrowDown");
  await page.getByText("EN", { exact: true }).click();
  await card
    .getByRole("button", { name: "Copy AI integration prompt", exact: true })
    .click();
  prompt = await page.evaluate(() => navigator.clipboard.readText());
  expect(prompt).toContain("Integrate ModelDock in this project");
  expect(prompt).toContain("/llms.txt");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(
    card.getByRole("heading", { name: "Connect another project’s AI" }),
  ).toBeVisible();
  await expect
    .poll(() =>
      page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    )
    .toBeTruthy();
  await card.screenshot({ path: "test-results/ai-documentation-mobile.png" });
});
