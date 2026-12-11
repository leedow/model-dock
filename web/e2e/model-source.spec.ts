import { test, expect } from "@playwright/test";

test("model sources distinguish local, remote and mock in the list and details", async ({
  page,
}) => {
  await page.goto("/models");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  await expect(
    page.getByRole("heading", { name: "模型管理", exact: true }),
  ).toBeVisible();
  const auth = await (await page.request.get("/api/v1/auth/me")).json();
  const adapters = (await (await page.request.get("/api/v1/adapters")).json())
    .data;
  const cases = [
    ["local.sensevoice.asr", "本地模型", "Local model"],
    ["openai_compatible.chat", "三方远程模型", "Third-party remote model"],
    ["edge.tts", "三方远程模型", "Third-party remote model"],
    ["zipvoice.tts", "三方远程模型", "Third-party remote model"],
    ["mock.chat", "Mock 模拟", "Mock"],
  ];
  const prefix = `source-${Date.now()}`;
  for (const [adapterName] of cases) {
    const adapter = adapters.find(
      (item: { name: string }) => item.name === adapterName,
    );
    const response = await page.request.post("/api/v1/models", {
      headers: { "X-CSRF-Token": auth.csrf_token },
      data: {
        name: `${prefix}-${adapterName}`,
        adapter: adapterName,
        capability: adapter.capability,
        enabled: false,
        device: "cpu",
        memory_mb: 0,
        config: adapter.config_example,
      },
    });
    expect(response.ok()).toBeTruthy();
  }
  await page.reload();
  await page.getByRole("textbox", { name: "搜索模型名称…" }).fill(prefix);
  for (const [adapter, label] of cases) {
    const row = page.getByRole("article").filter({
      has: page.getByText(`${prefix}-${adapter}`, { exact: true }),
    });
    await expect(row.getByText(label, { exact: true })).toBeVisible();
    await row.getByText(`${prefix}-${adapter}`, { exact: true }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByText(label, { exact: true })).toBeVisible();
    await dialog.getByRole("button", { name: "Close", exact: true }).click();
  }
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  const language = page.getByRole("combobox", { name: "语言", exact: true });
  await language.focus();
  await language.press("ArrowDown");
  await page
    .locator(".ant-select-dropdown:visible")
    .getByText("EN", { exact: true })
    .click();
  await expect(
    page.getByRole("textbox", { name: "Search models…" }),
  ).toBeVisible();
  for (const [adapter, , label] of cases) {
    await expect(
      page
        .getByRole("article")
        .filter({
          has: page.getByText(`${prefix}-${adapter}`, { exact: true }),
        })
        .getByText(label, { exact: true }),
    ).toBeVisible();
  }
});
