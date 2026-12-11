import { test, expect } from "@playwright/test";

test("CosyVoice catalog, configured speakers and WAV task", async ({
  page,
}) => {
  await page.goto("/models");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  await expect(
    page.getByRole("heading", { name: "模型管理", exact: true }),
  ).toBeVisible();
  await page.goto("/adapters");
  await page.getByRole("textbox", { name: "搜索适配器名称" }).fill("cosyvoice");
  await expect(page.getByRole("table").getByRole("row")).toHaveCount(2);
  await page
    .getByRole("button", { name: "查看 cosyvoice.tts 详情", exact: true })
    .click();
  await expect(page.getByRole("dialog").locator("pre").first()).toContainText(
    "prompt_wav_path",
  );
  const auth = await (await page.request.get("/api/v1/auth/me")).json();
  const name = `cosy-browser-${Date.now()}`;
  const created = await page.request.post("/api/v1/models", {
    headers: { "X-CSRF-Token": auth.csrf_token },
    data: {
      name,
      adapter: "cosyvoice.tts",
      capability: "tts",
      device: "cpu",
      memory_mb: 0,
      enabled: true,
      config: {
        base_url: "http://cosyvoice:50000",
        mode: "sft",
        voices: ["中文女", "中文男"],
        sample_rate: 22050,
      },
    },
  });
  expect(created.ok()).toBeTruthy();
  await page.goto(`/playground?model=${name}`);
  await expect(
    page.getByText("CosyVoice 使用独立部署的服务", { exact: false }),
  ).toBeVisible();
  await expect(page.getByLabel("语速", { exact: true })).toHaveCount(0);
  await page
    .getByRole("textbox", { name: "合成文本" })
    .fill("浏览器离线协议测试");
  await page.getByRole("button", { name: "提交任务", exact: true }).click();
  await expect(page.locator("audio")).toBeVisible({ timeout: 15000 });
  await expect
    .poll(() =>
      page
        .locator("audio")
        .evaluate((audio: HTMLAudioElement) => audio.readyState),
    )
    .toBeGreaterThanOrEqual(2);
});
