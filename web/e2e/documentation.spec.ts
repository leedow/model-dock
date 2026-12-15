import { test, expect, type Page } from "@playwright/test";
import { execFile } from "node:child_process";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { promisify } from "node:util";

async function login(page: Page) {
  await page.goto("/documentation");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  await expect(
    page.getByRole("heading", { name: "几行代码，连接你的模型。" }),
  ).toBeVisible();
}

test("endpoint contracts cover all task capabilities, lifecycle actions and bilingual responses", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await login(page);
  const reference = page.locator(".api-reference");
  await reference
    .getByRole("tab", { name: new RegExp("^POST /v1/tasks\\s") })
    .click();
  const active = reference.locator(".ant-collapse-item-active");
  await expect(active).toContainText("model 和 capability 放在顶层");
  await expect(
    active.getByRole("cell", { name: "prompt", exact: true }),
  ).toBeVisible();
  await expect(
    active
      .getByRole("row")
      .filter({ has: page.getByRole("cell", { name: "n", exact: true }) }),
  ).toContainText("maximum: 4");
  for (const [label, field, example] of [
    ["语音合成 (tts)", "input", '"model": "mock-tts"'],
    ["语音识别 (asr)", "file_id", '"file_id": "uploaded-audio-id"'],
    ["视频 (video)", "audio_end", '"operation": "image_to_video"'],
    ["字幕 (subtitle)", "text_file_id", '"model": "your-subtitle-model"'],
  ]) {
    await active.getByRole("tab", { name: label, exact: true }).click();
    const panel = active.getByRole("tabpanel", { name: label, exact: true });
    await expect(
      panel.getByRole("cell", { name: field, exact: true }),
    ).toBeVisible();
    await expect(panel.locator("pre")).toContainText(example);
  }
  await reference
    .getByRole("tab", { name: new RegExp("^GET /v1/tasks\\s") })
    .click();
  await expect(active).toContainText("total 是应用筛选后");
  await expect(
    active.getByRole("cell", { name: "data[].status", exact: true }),
  ).toBeVisible();
  await expect(active.locator("pre")).toContainText('"total": 1');
  await reference
    .getByRole("tab", {
      name: new RegExp("^POST /v1/tasks/\\{task_id\\}/cancel\\s"),
    })
    .click();
  await expect(active).toContainText("运行任务先置 cancel_requested=true");
  await expect(active.locator("pre")).toContainText('"cancel_requested": true');
  await reference
    .getByRole("tab", {
      name: new RegExp("^POST /v1/tasks/\\{task_id\\}/retry\\s"),
    })
    .click();
  await expect(active).toContainText("409 invalid_task_state");
  await reference
    .getByRole("tab", { name: new RegExp("^GET /v1/tasks/\\{task_id\\}\\s") })
    .click();
  await expect(active.locator("pre")).toContainText('"status": "succeeded"');
  const pronunciation = reference.getByRole("tab", {
    name: /^POST \/v1\/audio\/pronunciation\s/,
  });
  await pronunciation.click();
  await expect(active).toContainText("同步评测普通话或英语发音");
  await expect(active).toContainText("multipart/form-data");
  await expect(active).toContainText("reference_text");
  await expect(active).toContainText("words[].syllables[].heard_tone");
  await expect(active).toContainText("words[].phones[].ipa");
  await expect(active).toContainText("language=en");
  await reference
    .getByRole("tab", { name: new RegExp("^POST /v1/chat/completions\\s") })
    .click();
  await expect(
    active.getByRole("row").filter({
      has: page.getByRole("cell", { name: "temperature", exact: true }),
    }),
  ).toContainText("maximum: 2");
  const schema = await (await page.request.get("/openapi.json")).json();
  const count = Object.entries(schema.paths)
    .filter(([path]) => path.startsWith("/v1/"))
    .reduce(
      (sum, [, methods]) => sum + Object.keys(methods as object).length,
      0,
    );
  await expect(reference.locator(".api-endpoint-label")).toHaveCount(count);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page
    .getByRole("combobox", { name: "语言", exact: true })
    .press("ArrowDown");
  await page.getByText("EN", { exact: true }).click();
  await expect(reference).toContainText("API reference");
  await expect(active).toContainText("Request parameters");
  await expect(active).toContainText(
    "max_tokens and max_completion_tokens are mutually exclusive",
  );
  await pronunciation.click();
  await expect(active).toContainText(
    "Assess Mandarin or English pronunciation synchronously",
  );
  expect(errors).toEqual([]);
});

test("task documentation stays usable on mobile and in dark theme", async ({
  page,
}) => {
  await login(page);
  await page.setViewportSize({ width: 390, height: 844 });
  const reference = page.locator(".api-reference");
  await reference
    .getByRole("tab", { name: new RegExp("^POST /v1/tasks\\s") })
    .click();
  await reference
    .getByRole("button", { name: "更多任务类型", exact: true })
    .click();
  await page.getByRole("option", { name: "视频 (video)", exact: true }).click();
  await expect(
    reference.getByRole("tabpanel", { name: "视频 (video)", exact: true }),
  ).toContainText("end_image_file_id");
  const layout = await page.evaluate(() => ({
    width: window.innerWidth,
    scrollWidth: document.documentElement.scrollWidth,
    wide: [...document.querySelectorAll("body *")]
      .filter((el) => el.getBoundingClientRect().width > window.innerWidth)
      .map((el) => ({
        tag: el.tagName,
        cls: el.className,
        width: el.getBoundingClientRect().width,
      }))
      .slice(0, 20),
  }));
  expect(layout.scrollWidth, JSON.stringify(layout)).toBeLessThanOrEqual(
    layout.width,
  );
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.getByRole("button", { name: "导航菜单", exact: true }).click();
  const navigation = page.getByRole("dialog", { name: "导航菜单" });
  await navigation.getByRole("button", { name: "外观", exact: true }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await navigation.getByRole("button", { name: "关闭导航菜单" }).click();
  await expect(navigation).toBeHidden();
  await reference.scrollIntoViewIfNeeded();
  await page.screenshot({
    path: "test-results/documentation-mobile.png",
    fullPage: true,
  });
});

test("OpenAPI loading failure can be retried", async ({ page }) => {
  let unavailable = true;
  await page.route("**/openapi.json", async (route) => {
    if (unavailable)
      await route.fulfill({
        status: 503,
        json: { error: { message: "Offline", code: "offline" } },
      });
    else await route.continue();
  });
  await login(page);
  const reference = page.locator(".api-reference");
  await expect(
    reference.getByRole("alert").filter({ hasText: "接口定义加载失败" }),
  ).toBeVisible();
  unavailable = false;
  await reference.getByRole("button", { name: "刷新", exact: true }).click();
  await expect(
    reference.getByRole("tab", { name: new RegExp("^POST /v1/tasks\\s") }),
  ).toBeVisible();
  await expect(
    reference.getByText("接口定义加载失败，请刷新重试。"),
  ).toHaveCount(0);
});

test("integration guide explains endpoint purposes and its full example runs with an API key", async ({
  page,
}) => {
  await login(page);
  const guide = page.locator(".integration-guide");
  await expect(
    guide.getByRole("heading", { name: "业务系统对接流程" }),
  ).toBeVisible();
  await expect(guide.locator("ol > li")).toHaveCount(6);
  await expect(guide).toContainText("data[].id 作为 model");
  await expect(guide.getByRole("table")).toContainText(
    "上传 WAV → POST /v1/tasks (capability=asr)",
  );
  const reference = page.locator(".api-reference");
  const schema = await (await page.request.get("/openapi.json")).json();
  for (const [path, operations] of Object.entries(schema.paths)) {
    if (!path.startsWith("/v1/")) continue;
    for (const [method, operation] of Object.entries(
      operations as Record<string, { summary: string; description: string }>,
    )) {
      const label = `${method.toUpperCase()} ${path}`;
      const escaped = label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const tab = reference.getByRole("tab", {
        name: new RegExp(`^${escaped}\\s`),
      });
      await expect(tab).toContainText(operation.summary.split(" / ")[0]);
      expect(operation.description).toContain("\n\n");
      await tab.click();
      const detail = reference.locator(".ant-collapse-item-active");
      await expect(
        detail.getByRole("heading", { name: "接口用途", exact: true }),
      ).toBeVisible();
      await expect(
        detail.getByRole("heading", { name: "调用后做什么", exact: true }),
      ).toBeVisible();
    }
  }
  await page
    .getByRole("link", { name: "查看完整对接示例", exact: true })
    .click();
  await page
    .getByRole("tab", { name: "完整对接：上传与异步识别", exact: true })
    .click();
  const source = await readFile(
    resolve("../examples/integration_flow.py"),
    "utf-8",
  );
  const origin = new URL(page.url()).origin;
  await expect(page.locator("#integration-examples pre")).toHaveText(
    source.replace("http://localhost:8000", origin),
  );

  const auth = await (await page.request.get("/api/v1/auth/me")).json();
  const csrf = { "X-CSRF-Token": auth.csrf_token };
  const models = (await (await page.request.get("/api/v1/models")).json()).data;
  const asr = models.find(
    (model: { name: string }) => model.name === "mock-asr",
  );
  const keyResponse = await page.request.post("/api/v1/keys", {
    headers: csrf,
    data: { name: "integration-guide-test", model_ids: [asr.id] },
  });
  expect(keyResponse.status()).toBe(201);
  const key = await keyResponse.json();
  const audio = await page.request.post("/v1/audio/speech", {
    headers: csrf,
    data: { model: "mock-tts", input: "guide fixture" },
  });
  expect(audio.ok()).toBeTruthy();
  const directory = resolve("test-results/integration-flow");
  await mkdir(directory, { recursive: true });
  const wav = resolve(directory, "input.wav");
  const output = resolve(directory, "transcript.txt");
  await writeFile(wav, await audio.body());
  try {
    await promisify(execFile)(
      resolve("../.venv/bin/python"),
      [resolve("../examples/integration_flow.py")],
      {
        env: {
          ...process.env,
          MODELDock_BASE_URL: origin,
          MODELDock_API_KEY: key.secret,
          MODELDock_ASR_MODEL: "mock-asr",
          MODELDock_INPUT_WAV: wav,
          MODELDock_OUTPUT_TEXT: output,
        },
        timeout: 20000,
      },
    );
    expect(await readFile(output, "utf-8")).toContain("模拟语音转写");
  } finally {
    expect(
      (
        await page.request.delete(`/api/v1/keys/${key.id}`, { headers: csrf })
      ).status(),
    ).toBe(204);
  }
  await page.evaluate(() => window.scrollTo(0, 0));
  await page
    .getByRole("combobox", { name: "语言", exact: true })
    .press("ArrowDown");
  await page.getByText("EN", { exact: true }).click();
  await expect(
    guide.getByRole("heading", { name: "Integrate your application" }),
  ).toBeVisible();
  await reference.getByRole("tab", { name: /^POST \/v1\/files\s/ }).click();
  await expect(reference.locator(".ant-collapse-item-active")).toContainText(
    "Uploading alone does not start inference",
  );
});
