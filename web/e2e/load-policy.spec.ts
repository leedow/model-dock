import { test, expect } from "@playwright/test";

test("local model load policies survive edits and protect resident models", async ({
  page,
}) => {
  await page.goto("/models");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  await page.getByRole("button", { name: "添加模型", exact: true }).click();
  const form = page.getByRole("dialog");
  const select = async (name: string, value: string) => {
    await form.getByLabel(name, { exact: true }).press("ArrowDown");
    await page
      .locator(".ant-select-dropdown:visible")
      .getByText(value, { exact: true })
      .click();
  };
  const name = "browser-resident-asr";
  await form.getByLabel("名称", { exact: true }).fill(name);
  await expect(form.getByLabel("加载策略")).toHaveCount(0);
  await select("能力", "语音识别");
  await select("适配器", "local.sensevoice.asr");
  await select("加载策略", "永久驻留");
  await form.getByLabel("名称", { exact: true }).focus();
  await page.screenshot({
    path: "test-results/load-policy-editor.png",
    animations: "disabled",
  });
  await expect(form.getByLabel("空闲释放 (秒)")).toBeDisabled();
  await form.getByRole("switch").click();
  await form.getByRole("button", { name: "保存", exact: true }).click();
  await expect(form).toBeHidden();
  const search = page.getByPlaceholder("搜索模型名称…");
  await search.fill(name);
  const card = page.getByRole("article", { name, exact: true });
  await expect(card.getByText("永久驻留")).toBeVisible();
  await expect(card.getByText("已就绪")).toBeVisible();
  await expect(
    card.getByRole("button", { name: "卸载", exact: true }),
  ).toBeDisabled();
  const toggle = async (label: string) => {
    await card.getByRole("button", { name: label, exact: true }).click();
    await page.getByRole("button", { name: /确\s*定/ }).click();
  };
  await toggle("停用");
  await expect(card.getByText("未加载")).toBeVisible();
  await toggle("启用");
  await expect(card.getByText("已就绪")).toBeVisible();
  await toggle("停用");
  await card.getByRole("button", { name: "编辑", exact: true }).click();
  await expect(form.getByText("永久驻留", { exact: true })).toBeVisible();
  await select("加载策略", "启动预加载");
  await expect(form.getByLabel("空闲释放 (秒)")).toBeEnabled();
  await form.getByRole("switch").click();
  await form.getByRole("button", { name: "保存", exact: true }).click();
  await expect(form).toBeHidden();
  await expect(card.getByText("已就绪")).toBeVisible();
  await page.reload();
  await search.fill(name);
  await expect(card.getByText("启动预加载")).toBeVisible();
  await page
    .getByRole("combobox", { name: "语言", exact: true })
    .press("ArrowDown");
  await page
    .locator(".ant-select-dropdown:visible")
    .getByText("EN", { exact: true })
    .click();
  await expect(card.getByText("Preload at startup")).toBeVisible();
  await expect(
    card.getByRole("button", { name: "Unload", exact: true }),
  ).toBeEnabled();
  await page.keyboard.press("Escape");
  await page.screenshot({
    animations: "disabled",
    path: "test-results/load-policy.png",
    fullPage: true,
  });
});

test("a failed resident model can be retried by an administrator only", async ({
  page,
}) => {
  const api = page.request;
  const signIn = async (username: string) => {
    const result = await api.post("/api/v1/auth/login", {
      data: { username, password: "browser-test-password" },
    });
    expect(result.ok()).toBeTruthy();
    return { "X-CSRF-Token": (await result.json()).csrf_token };
  };
  const headers = await signIn("admin");
  const name = "browser-policy-error";
  const model = await api.post("/api/v1/models", {
    headers,
    data: {
      name,
      adapter: "local.sensevoice.asr",
      capability: "asr",
      device: "cpu",
      enabled: true,
      load_policy: "resident",
      config: { model_path: "missing-test-model" },
    },
  });
  expect(model.ok()).toBeTruthy();
  const { id } = await model.json();
  await page.goto("/models");
  const search = page.getByPlaceholder("搜索模型名称…");
  await search.fill(name);
  const card = page.getByRole("article", { name, exact: true });
  await expect(card.getByText(/自动恢复已停止/)).toBeVisible();
  const retry = card.getByRole("button", { name: "重试", exact: true });
  const response = page.waitForResponse((r) =>
    r.url().endsWith("/models/" + id + "/load"),
  );
  await retry.press("Enter");
  expect((await response).status()).toBe(202);
  const username = "policy-reader";
  expect(
    (
      await api.post("/api/v1/users", {
        headers,
        data: { username, password: "browser-test-password", model_ids: [id] },
      })
    ).ok(),
  ).toBeTruthy();
  await api.post("/api/v1/auth/logout", { headers });
  const reader = await signIn(username);
  await page.reload();
  await expect(card.getByText(/请联系管理员/)).toBeVisible();
  await expect(retry).toHaveCount(0);
  expect(
    (
      await api.post("/api/v1/models/" + id + "/load", { headers: reader })
    ).status(),
  ).toBe(403);
  const restored = await signIn("admin");
  expect(
    (
      await api.post("/api/v1/models/" + id + "/disable", { headers: restored })
    ).ok(),
  ).toBeTruthy();
});
