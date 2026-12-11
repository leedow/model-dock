import { test, expect, type Page } from "@playwright/test";

const longName = `model-${"long-name-".repeat(18)}chat`;

async function setup(page: Page) {
  await page.goto("/models");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  await expect(page.getByRole("article").first()).toBeVisible();
  const original = (
    await (await page.request.get("/api/v1/models")).json()
  ).data.find((model: { name: string }) => model.name === "mock-chat");
  const data = [
    ...Array.from({ length: 13 }, (_, index) => ({
      ...original,
      id: `fixture-chat-${index}`,
      name: index === 0 ? longName : `fixture-chat-${index}`,
    })),
    ...["image", "tts", "asr", "video", "subtitle"].map((capability) => ({
      ...original,
      id: `fixture-${capability}`,
      name: `fixture-${capability}`,
      capability,
    })),
  ];
  await page.route("**/api/v1/models", (route) =>
    route.fulfill({ json: { data } }),
  );
  await page.reload();
  await expect(page.getByRole("status")).toContainText("共 18 个模型");
}

test("model cards combine type tabs, search, pagination and details", async ({
  page,
}) => {
  await setup(page);
  await expect(page.getByRole("article")).toHaveCount(12);
  await page.getByTitle("2", { exact: true }).click();
  await expect(page.getByRole("article")).toHaveCount(6);
  const search = page.getByRole("textbox", { name: "搜索模型名称…" });
  await search.fill("fixture-chat-12");
  await expect(page.getByRole("article")).toHaveCount(1);
  await search.fill("");
  await expect(page.getByRole("article")).toHaveCount(12);
  for (const [label, capability] of [
    ["图像生成", "image"],
    ["语音合成", "tts"],
    ["语音识别", "asr"],
    ["视频", "video"],
    ["字幕", "subtitle"],
  ]) {
    const tab = page.getByRole("tab", { name: `${label} 1`, exact: true });
    await tab.click();
    await expect(tab).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("article")).toHaveCount(1);
    await expect(page.getByRole("article")).toHaveAttribute(
      "aria-label",
      `fixture-${capability}`,
    );
  }
  await page.getByRole("tab", { name: "文本对话 13", exact: true }).click();
  await search.fill("fixture-image");
  await expect(page.getByRole("article")).toHaveCount(0);
  await expect(
    page.getByText("暂无匹配的模型，请尝试其他类型或搜索条件。"),
  ).toBeVisible();
  await page.getByRole("tab", { name: "全部 18", exact: true }).click();
  await expect(
    page.getByRole("article", { name: "fixture-image", exact: true }),
  ).toBeVisible();
  await search.fill("");
  const card = page.getByRole("article", { name: longName, exact: true });
  const title = card.getByRole("button", { name: longName, exact: true });
  const titleLayout = await title.evaluate((element) => ({
    height: element.clientHeight,
    line: parseFloat(getComputedStyle(element).lineHeight),
  }));
  expect(titleLayout.height).toBeLessThanOrEqual(titleLayout.line * 2 + 1);
  await title.click();
  await expect(page.getByRole("dialog")).toContainText("模型来源");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await page.getByRole("tab", { name: "全部 18", exact: true }).focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("tab", { name: /文本对话 13/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.screenshot({
    path: "test-results/models-cards-desktop.png",
    fullPage: true,
  });
});

test("model cards fit mobile and dark English layouts with long names", async ({
  page,
}) => {
  await setup(page);
  await page.setViewportSize({ width: 390, height: 844 });
  const card = page.getByRole("article", { name: longName, exact: true });
  await expect(card).toBeVisible();
  const layout = await page.locator(".models-grid").evaluate((grid) => ({
    columns: getComputedStyle(grid).gridTemplateColumns.split(" ").length,
    scroll: document.documentElement.scrollWidth,
    width: window.innerWidth,
  }));
  expect(layout.columns).toBe(1);
  expect(layout.scroll).toBeLessThanOrEqual(layout.width);
  await page.getByRole("button", { name: "导航菜单", exact: true }).click();
  const navigation = page.getByRole("dialog");
  await navigation.getByRole("button", { name: "外观", exact: true }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await navigation
    .getByRole("combobox", { name: "语言", exact: true })
    .press("ArrowDown");
  await page
    .locator(".ant-select-dropdown:visible")
    .getByText("EN", { exact: true })
    .click();
  await navigation
    .getByRole("button", { name: "Close navigation menu" })
    .click();
  await expect(navigation).toBeHidden();
  await expect(
    card.getByText("In-flight requests · 0", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "More model types", exact: true })
    .click();
  await page.getByRole("option", { name: "Subtitles 1", exact: true }).click();
  await expect(
    page.getByRole("article", { name: "fixture-subtitle", exact: true }),
  ).toBeVisible();
  await page.getByRole("textbox", { name: "Search models…" }).click();
  await expect(
    page.getByRole("listbox", { name: "More model types" }),
  ).not.toBeVisible();
  await expect(
    page.getByRole("textbox", { name: "Search models…" }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({
    path: "test-results/models-cards-mobile-dark.png",
    fullPage: true,
  });
});

test("model descriptions can be created, edited and read from cards and details", async ({
  page,
}) => {
  await page.goto("/models");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  const name = `described-${Date.now()}`;
  const description =
    "用于验证文本对话接口和流式响应的模拟模型，不提供真实推理。";
  await page.getByRole("button", { name: "添加模型", exact: true }).click();
  await page.getByLabel("名称", { exact: true }).fill(name);
  await page.getByLabel("模型简介", { exact: true }).fill(description);
  await page.getByRole("button", { name: "保存", exact: true }).click();
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await page.getByRole("textbox", { name: "搜索模型名称…" }).fill(name);
  const card = page.getByRole("article", { name, exact: true });
  await expect(card.getByText(description, { exact: true })).toBeVisible();
  for (const hidden of ["运行设备", "显存预算", "空闲释放"]) {
    await expect(card.getByText(hidden, { exact: true })).toHaveCount(0);
  }
  await card.getByRole("button", { name: "编辑", exact: true }).click();
  await expect(page.getByLabel("模型简介", { exact: true })).toHaveValue(
    description,
  );
  const edited = `${description}\n支持保存自定义说明 <script>plain text</script>`;
  await page.getByLabel("模型简介", { exact: true }).fill(edited);
  await page.getByRole("button", { name: "保存", exact: true }).click();
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await page.reload();
  await page.getByRole("textbox", { name: "搜索模型名称…" }).fill(name);
  await expect(card.locator(".model-card-description")).toHaveText(edited);
  await card.getByRole("button", { name: "详情", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText(edited);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Close", exact: true })
    .click();
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await card.getByRole("button", { name: "编辑", exact: true }).click();
  await page.getByLabel("模型简介", { exact: true }).fill("");
  await page.getByRole("button", { name: "保存", exact: true }).click();
  await expect(card.getByText("暂无模型简介", { exact: true })).toBeVisible();
});
