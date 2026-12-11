import { expect, test } from "@playwright/test";

test("administrator downloads a local text model and registers its CUDA configuration", async ({
  page,
}) => {
  await page.goto("/models");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  await page.getByRole("button", { name: "主模型下载", exact: true }).click();
  const drawer = page.getByRole("dialog", { name: "主模型下载" });
  await expect(
    drawer.getByText("Nanbeige4.3-3B", { exact: true }),
  ).toBeVisible();
  await expect(drawer.getByText("Qwen3.5-9B", { exact: true })).toBeVisible();
  const preset = drawer.locator(".ant-card").filter({
    has: page.getByText("Qwen3.5-4B", { exact: true }),
  });
  await expect(preset).toContainText("Q4_K_M · 约 2.74 GB · 默认 CUDA");
  await preset.getByRole("button", { name: "下载模型", exact: true }).click();
  const register = drawer.getByRole("button", { name: "创建模型配置" });
  await expect(register).toBeVisible();
  const [response] = await Promise.all([
    page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        response.url().endsWith("/register"),
    ),
    register.click(),
  ]);
  expect(response.status()).toBe(201);
  expect(await response.json()).toMatchObject({
    name: "local-qwen3.5-4b",
    device: "cuda:0",
    memory_mb: 4608,
    adapter: "local.llama_cpp.chat",
    enabled: false,
  });
});
