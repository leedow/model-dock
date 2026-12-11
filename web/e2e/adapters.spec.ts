import { test, expect, type Page } from "@playwright/test";
import type { AdapterDescriptor } from "../src/types";

async function login(page: Page) {
  await page.goto("/adapters");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  await expect(
    page.getByRole("heading", { name: "适配器", exact: true }),
  ).toBeVisible();
}

async function select(page: Page, name: string, option: string) {
  const control = page.getByRole("combobox", { name, exact: true });
  await control.focus();
  await control.press("ArrowDown");
  await page
    .locator(".ant-select-dropdown:visible")
    .getByText(option, { exact: true })
    .click();
}

test("adapter registry, combined filters, details, templates and bilingual theme persistence", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await login(page);
  const response = await page.request.get("/api/v1/adapters");
  expect(response.ok()).toBeTruthy();
  const adapters: AdapterDescriptor[] = (await response.json()).data;
  const table = page.getByRole("table");
  await expect(table.getByRole("row")).toHaveCount(adapters.length + 1);
  for (const adapter of adapters) {
    await expect(table.getByText(adapter.name, { exact: true })).toBeVisible();
    await expect(
      table.getByText(adapter.description!, { exact: true }),
    ).toBeVisible();
  }
  await expect(page.getByRole("alert")).toContainText("不代表当前环境已就绪");
  await page
    .getByRole("textbox", { name: "搜索适配器名称" })
    .fill("  WHISPER  ");
  await expect(table.getByRole("row")).toHaveCount(3);
  await select(page, "能力", "语音识别");
  await select(page, "类型", "本地引擎");
  await expect(table.getByRole("row")).toHaveCount(2);
  await expect(table).toContainText("local.faster_whisper.asr");
  await page
    .getByRole("textbox", { name: "搜索适配器名称" })
    .fill("no-such-adapter");
  await expect(page.getByText("暂无匹配的适配器")).toBeVisible();
  await page.getByRole("textbox", { name: "搜索适配器名称" }).fill("");
  await select(page, "能力", "全部能力");
  await select(page, "类型", "全部类型");
  await page
    .getByRole("button", {
      name: "查看 openai_compatible.chat 详情",
      exact: true,
    })
    .click();
  let drawer = page.getByRole("dialog", {
    name: "openai_compatible.chat",
    exact: true,
  });
  await expect(
    drawer.getByRole("heading", { name: "适配器简介", exact: true }),
  ).toBeVisible();
  await expect(drawer).toContainText(
    adapters.find((adapter) => adapter.name === "openai_compatible.chat")!
      .description!,
  );
  await expect(drawer).toContainText("配置示例");
  await expect(drawer.locator("pre").first()).toContainText('"api_key_env"');
  await drawer.getByText("配置 JSON Schema", { exact: true }).click();
  await expect(drawer.locator("pre").nth(1)).toContainText('"properties"');
  await drawer.getByText("请求参数 JSON Schema", { exact: true }).click();
  await expect(drawer.locator("pre").nth(2)).toContainText('"messages"');
  await drawer.getByRole("button", { name: "Close", exact: true }).click();
  await page
    .getByRole("button", { name: "查看 mock.chat 详情", exact: true })
    .click();
  drawer = page.getByRole("dialog", { name: "mock.chat", exact: true });
  await expect(drawer.getByRole("alert")).toContainText("输出为模拟结果");
  await drawer.getByRole("button", { name: "Close", exact: true }).click();
  await page
    .getByRole("button", { name: "查看 template.local 详情", exact: true })
    .click();
  drawer = page.getByRole("dialog", { name: "template.local", exact: true });
  await expect(drawer.getByRole("alert")).toContainText("停用草稿");
  await expect(drawer.locator("pre")).toHaveCount(0);
  await drawer.getByRole("button", { name: "Close", exact: true }).click();
  await expect(drawer).not.toBeVisible();
  await expect(
    page.getByRole("button", { name: "查看 template.local 详情", exact: true }),
  ).toBeFocused();
  await page.evaluate(() => window.scrollTo(0, 0));
  await select(page, "语言", "EN");
  await expect(
    page.getByRole("heading", { name: "Adapters", exact: true }),
  ).toBeVisible();
  await expect(table).toContainText("Development template");
  for (const adapter of adapters) {
    await expect(
      table.getByText(adapter.description_en!, { exact: true }),
    ).toBeVisible();
  }
  await page
    .getByRole("button", { name: "View mock.tts details", exact: true })
    .click();
  drawer = page.getByRole("dialog", { name: "mock.tts", exact: true });
  await expect(
    drawer.getByRole("heading", { name: "Adapter description", exact: true }),
  ).toBeVisible();
  await expect(drawer).toContainText("WAV tones");
  await drawer.getByRole("button", { name: "Close", exact: true }).click();
  await expect(drawer).not.toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.getByRole("button", { name: "Appearance", exact: true }).click();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Adapters", exact: true }),
  ).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(
    page.locator(".ant-table-wrapper .ant-spin-spinning"),
  ).toHaveCount(0);
  await page.screenshot({
    path: "test-results/adapters-dark.png",
    fullPage: true,
    animations: "disabled",
  });
  expect(errors).toEqual([]);
});

test("ordinary user can browse adapters on mobile without model grants", async ({
  page,
}) => {
  await login(page);
  const auth = await (await page.request.get("/api/v1/auth/me")).json();
  const headers = { "X-CSRF-Token": auth.csrf_token };
  const username = `adapter-reader-${Date.now()}`;
  const created = await page.request.post("/api/v1/users", {
    headers,
    data: { username, password: "adapter-reader-password", model_ids: [] },
  });
  expect(created.ok()).toBeTruthy();
  expect(
    (await page.request.post("/api/v1/auth/logout", { headers })).ok(),
  ).toBeTruthy();
  expect(
    (
      await page.request.post("/api/v1/auth/login", {
        data: { username, password: "adapter-reader-password" },
      })
    ).ok(),
  ).toBeTruthy();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/models");
  await expect(
    page.getByRole("heading", { name: "模型管理", exact: true }),
  ).toBeVisible();
  expect(
    (await (await page.request.get("/api/v1/models")).json()).data,
  ).toEqual([]);
  await page.getByRole("button", { name: "导航菜单", exact: true }).click();
  const navigation = page.getByRole("dialog", { name: "导航菜单" });
  await navigation.getByRole("link", { name: "适配器", exact: true }).click();
  await expect(navigation).toBeHidden();
  await expect(
    page.getByRole("heading", { name: "适配器", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("table")).toContainText("local.sensevoice.asr");
  await select(page, "类型", "开发模板");
  await expect(page.getByRole("table").getByRole("row")).toHaveCount(3);
  await expect(page.locator(".ant-select-dropdown:visible")).toHaveCount(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: "test-results/adapters-mobile.png",
    fullPage: true,
    animations: "disabled",
  });
  await page
    .getByRole("button", { name: "查看 template.remote 详情", exact: true })
    .click();
  await expect(page.getByRole("dialog")).toContainText("停用草稿");
  await expect(
    page
      .getByRole("dialog")
      .getByRole("heading", { name: "适配器简介", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("dialog")).toContainText(
    "远程服务适配器开发骨架",
  );
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await page.getByRole("dialog").screenshot({
    path: "test-results/adapters-mobile-detail.png",
    animations: "disabled",
  });
});

test("registry loading, error recovery and empty response", async ({
  page,
}) => {
  await login(page);
  let release: () => void = () => {};
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  let mode = "loading";
  await page.route("**/api/v1/adapters", async (route) => {
    if (mode === "loading") await pending;
    if (mode === "error") {
      await route.fulfill({
        status: 503,
        json: {
          error: { message: "Registry unavailable", code: "unavailable" },
        },
      });
    } else if (mode === "empty") {
      await route.fulfill({ json: { data: [] } });
    } else {
      await route.continue();
    }
  });
  await page.reload();
  await expect(
    page.locator(".ant-table-wrapper .ant-spin-spinning"),
  ).toBeVisible();
  mode = "error";
  release();
  await expect(
    page.getByRole("alert").filter({ hasText: "Registry unavailable" }),
  ).toBeVisible();
  mode = "ready";
  await page.getByRole("button", { name: "刷新", exact: true }).click();
  await expect(page.getByRole("table")).toContainText("mock.chat");
  await expect(page.getByText("Registry unavailable")).toHaveCount(0);
  mode = "empty";
  await page.getByRole("button", { name: "刷新", exact: true }).click();
  await expect(page.getByText("暂无匹配的适配器")).toBeVisible();
});

test("missing description metadata has a readable fallback", async ({
  page,
}) => {
  await login(page);
  await page.route("**/api/v1/adapters", (route) =>
    route.fulfill({
      json: {
        data: [
          { name: "custom.legacy", capability: "chat", implemented: true },
        ],
      },
    }),
  );
  await page.reload();
  await expect(
    page.getByRole("table").getByText("暂无适配器简介", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "查看 custom.legacy 详情", exact: true })
    .click();
  await expect(
    page.getByRole("dialog").getByText("暂无适配器简介", { exact: true }),
  ).toBeVisible();
});
