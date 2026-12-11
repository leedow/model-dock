import { test, expect } from "@playwright/test";

test("CUDA model configuration and explicit real versus simulated resources", async ({
  page,
}) => {
  // Browser-only readings; no driver, weights or external services are used.
  await page.route("**/api/v1/overview", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.runtime = {
      ...body.runtime,
      gpu_enabled: true,
      simulated: false,
      devices: [
        {
          id: "cuda:0",
          name: "Fixture NVIDIA GPU",
          total_mb: 8192,
          used_mb: 2048,
          free_mb: 6144,
          simulated: false,
        },
        ...body.runtime.devices,
      ],
    };
    await route.fulfill({ response, json: body });
  });
  await page.goto("/");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  await expect(page.getByText("真实 GPU", { exact: true })).toBeVisible();
  await expect(
    page.getByText("Fixture NVIDIA GPU", { exact: true }),
  ).toBeVisible();
  await page.getByRole("combobox", { name: "运行设备", exact: true }).focus();
  await page
    .getByRole("combobox", { name: "运行设备", exact: true })
    .press("ArrowDown");
  await page
    .getByText("virtual:0 · ModelDock Virtual GPU", { exact: true })
    .click();
  await expect(
    page.getByText("24 GB · SIMULATED", { exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "模型管理", exact: true }).click();
  await page.getByRole("button", { name: "添加模型", exact: true }).click();
  const drawer = page.getByRole("dialog", { name: "添加模型", exact: true });
  await drawer.getByLabel("名称", { exact: true }).fill("browser-cuda");
  await drawer.getByLabel("能力", { exact: true }).focus();
  await drawer.getByLabel("能力", { exact: true }).press("ArrowDown");
  await page
    .locator(".ant-select-dropdown:visible")
    .getByText("语音识别", { exact: true })
    .click();
  await drawer.getByLabel("适配器", { exact: true }).focus();
  await drawer.getByLabel("适配器", { exact: true }).press("ArrowDown");
  await page
    .locator(".ant-select-dropdown:visible")
    .getByText("local.sensevoice.asr", { exact: true })
    .click();
  await drawer.getByLabel("运行设备", { exact: true }).focus();
  await drawer.getByLabel("运行设备", { exact: true }).press("ArrowDown");
  await page
    .locator(".ant-select-dropdown:visible")
    .getByText("cuda:0 · NVIDIA GPU", { exact: true })
    .click();
  await expect(drawer.getByLabel("预计显存 (MB)", { exact: true })).toHaveValue(
    "2048",
  );
  await drawer.getByRole("button", { name: "保存", exact: true }).click();
  await expect(drawer).not.toBeVisible();
  const model = await page.evaluate(async () => {
    const { data } = await (await fetch("/api/v1/models")).json();
    return data.find((item: { name: string }) => item.name === "browser-cuda");
  });
  expect(model.device).toBe("cuda:0");
  expect(model.memory_mb).toBe(2048);
  expect(model.enabled).toBe(false);
});
