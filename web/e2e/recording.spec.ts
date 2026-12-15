import { test, expect, type Page } from "@playwright/test";

test.use({
  launchOptions: { args: ["--use-fake-device-for-media-stream"] },
  permissions: ["microphone"],
});

async function login(page: Page) {
  await page.goto("/");
  await page.getByLabel("用户名", { exact: true }).fill("admin");
  await page.getByLabel("密码", { exact: true }).fill("browser-test-password");
  await page.getByRole("button", { name: "登录工作台" }).click();
  await expect(
    page.getByRole("heading", { name: "模型服务，尽在掌握。" }),
  ).toBeVisible();
}

test("live microphone segments, final audio, retry, cancel and navigation cleanup", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await login(page);
  // Track the real browser audio tracks to verify device release after every exit.
  await page.evaluate(() => {
    const original = navigator.mediaDevices.getUserMedia.bind(
      navigator.mediaDevices,
    );
    const tracks: MediaStreamTrack[] = [];
    Object.assign(window, { recordingTracks: tracks });
    navigator.mediaDevices.getUserMedia = async (constraints) => {
      const stream = await original(constraints);
      tracks.push(...stream.getTracks());
      return stream;
    };
  });
  await page.getByRole("link", { name: "在线测试", exact: true }).click();
  await page.getByRole("button", { name: /语音识别/ }).click();
  await page.getByRole("button", { name: "开始录音识别" }).click();
  await expect(page.getByRole("status")).toContainText("正在录音");
  await expect(
    page.getByRole("button", { name: "发送", exact: true }),
  ).toBeDisabled();
  await expect(page.getByRole("button", { name: /图像生成/ })).toBeDisabled();
  await expect(page.locator(".transcript")).toContainText("模拟语音转写", {
    timeout: 15000,
  });
  // A result appears while recording continues, before stop is clicked.
  await expect(
    page.getByRole("button", { name: "停止录音并完成识别" }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "停止录音并完成识别" }).click();
  await expect(
    page.getByRole("button", { name: "开始录音识别" }),
  ).toBeEnabled();
  await expect
    .poll(
      async () =>
        (await page.locator(".transcript").innerText()).split("模拟语音转写")
          .length,
    )
    .toBeGreaterThanOrEqual(3);
  await expect(page.getByText("recording.wav", { exact: true })).toBeVisible();
  const preview = page.getByLabel("录音或上传音频预览");
  await expect
    .poll(() => preview.evaluate((audio: HTMLAudioElement) => audio.duration))
    .toBeGreaterThan(5);
  await page.screenshot({
    path: "test-results/live-recording.png",
    fullPage: true,
  });
  const released = () =>
    page.evaluate(() =>
      (
        window as unknown as { recordingTracks: MediaStreamTrack[] }
      ).recordingTracks.every((track) => track.readyState === "ended"),
    );
  expect(await released()).toBe(true);
  // The complete WAV can also use the existing synchronous upload flow.
  const response = page.waitForResponse(
    (r) =>
      r.url().endsWith("/v1/audio/transcriptions") &&
      r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "发送", exact: true }).click();
  expect((await response).ok()).toBe(true);
  await expect(
    page.getByRole("button", { name: "发送", exact: true }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "开始录音识别" }).click();
  await expect(page.getByRole("status")).toContainText("正在录音");
  await page.getByRole("button", { name: "取消录音", exact: true }).click();
  expect(await released()).toBe(true);
  await expect(page.getByRole("button", { name: /图像生成/ })).toBeEnabled();
  await page.getByRole("button", { name: "开始录音识别" }).click();
  await expect(page.getByRole("status")).toContainText("正在录音");
  await page
    .getByRole("link", { name: "任务中心", exact: true })
    .first()
    .click();
  await expect.poll(released).toBe(true);
  expect(errors).toEqual([]);
});

test("local ASR records with selected language, handles recognition failures and retries", async ({
  page,
}) => {
  await login(page);
  const auth = await (await page.request.get("/api/v1/auth/me")).json();
  const created = await page.request.post("/api/v1/models", {
    headers: { "X-CSRF-Token": auth.csrf_token },
    data: {
      name: "browser-recording-asr",
      capability: "asr",
      adapter: "local.sensevoice.asr",
      device: "cpu",
      enabled: true,
      config: { model_path: "asr/browser-fixture" },
    },
  });
  expect(created.status()).toBe(201);
  await page.goto("/playground?model=browser-recording-asr");
  await page
    .locator("form")
    .getByLabel("语言", { exact: true })
    .press("ArrowDown");
  await page.getByText("zh", { exact: true }).last().click();
  let requests = 0;
  await page.route("**/v1/audio/transcriptions", async (route) => {
    requests++;
    expect(route.request().postData()).toContain('name="language"\r\n\r\nzh');
    if (requests === 1) {
      await route.fulfill({
        status: 503,
        json: {
          error: {
            message: "Offline fixture failure",
            code: "fixture_failure",
          },
        },
      });
    } else await route.continue();
  });
  await page.getByRole("button", { name: "开始录音识别" }).click();
  await expect(page.getByText(/分段识别失败/)).toBeVisible({ timeout: 15000 });
  await expect(page.getByLabel("录音或上传音频预览")).toBeVisible();
  await page.getByRole("button", { name: "提交任务", exact: true }).click();
  await expect(page.locator(".transcript")).toContainText(
    "Browser speech fixture transcript",
  );
  await expect(page.getByText(/分段识别失败/)).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "开始录音识别" }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "开始录音识别" }).click();
  await expect(page.getByRole("status")).toContainText("正在录音");
  await expect(page.locator(".transcript")).toContainText(
    "Browser speech fixture transcript",
    { timeout: 15000 },
  );
  await page.getByRole("button", { name: "停止录音并完成识别" }).click();
  await expect(
    page.getByRole("button", { name: "开始录音识别" }),
  ).toBeEnabled();
  await expect(page.locator(".transcript")).not.toContainText("MOCK");
});

test("microphone permission errors and unavailable browsers keep WAV upload usable", async ({
  page,
}) => {
  await login(page);
  await page.goto("/playground?model=mock-asr");
  await page.evaluate(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      throw new DOMException("Denied for test", "NotAllowedError");
    };
  });
  await page.getByRole("button", { name: "开始录音识别" }).click();
  await expect(page.getByText(/麦克风权限被拒绝/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "开始录音识别" }),
  ).toBeEnabled();
  await page.evaluate(() =>
    Object.defineProperty(window, "AudioWorkletNode", {
      value: undefined,
      configurable: true,
    }),
  );
  await page.getByRole("button", { name: "开始录音识别" }).click();
  await expect(page.getByText(/当前环境不支持录音/)).toBeVisible();
  await expect(page.locator("input[type=file]")).toBeEnabled();
});

test("cancelling pending permission releases a late microphone stream", async ({
  page,
}) => {
  await login(page);
  await page.goto("/playground?model=mock-asr");
  await page.evaluate(() => {
    const original = navigator.mediaDevices.getUserMedia.bind(
      navigator.mediaDevices,
    );
    let resolve: () => void;
    const permission = new Promise<void>((done) => {
      resolve = done;
    });
    Object.assign(window, { allowMicrophone: () => resolve() });
    navigator.mediaDevices.getUserMedia = async (constraints) => {
      const stream = await original(constraints);
      Object.assign(window, { lateTracks: stream.getTracks() });
      await permission;
      return stream;
    };
  });
  await page.getByRole("button", { name: "开始录音识别" }).click();
  await expect(page.getByRole("status")).toContainText("等待麦克风授权");
  await page.getByRole("button", { name: "取消录音", exact: true }).click();
  await page.evaluate(() =>
    (window as unknown as { allowMicrophone: () => void }).allowMicrophone(),
  );
  await expect
    .poll(() =>
      page.evaluate(() => {
        const tracks = (
          window as unknown as { lateTracks?: MediaStreamTrack[] }
        ).lateTracks;
        return (
          tracks?.length &&
          tracks.every((track) => track.readyState === "ended")
        );
      }),
    )
    .toBe(true);
  await expect(
    page.getByRole("button", { name: "开始录音识别" }),
  ).toBeEnabled();
  await expect(page.getByRole("button", { name: /图像生成/ })).toBeEnabled();
  await expect(page.getByLabel("录音或上传音频预览")).toHaveCount(0);
});

test("recording automatically stops at its time limit and finishes pending recognition", async ({
  page,
}) => {
  await login(page);
  await page.goto("/playground?model=mock-asr");
  await page.clock.install();
  await page.getByRole("button", { name: "开始录音识别" }).click();
  await expect(page.getByRole("status")).toContainText("正在录音 · 1");
  await page.clock.fastForward(60_000);
  await expect(
    page.getByRole("button", { name: "开始录音识别" }),
  ).toBeEnabled();
  await expect(page.locator(".transcript")).toContainText("模拟语音转写");
  await expect(page.getByLabel("录音或上传音频预览")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "发送", exact: true }),
  ).toBeEnabled();
});

test("pronunciation sends the full recording and switches between Mandarin tones and English scores", async ({
  page,
}) => {
  await login(page);
  const auth = await (await page.request.get("/api/v1/auth/me")).json();
  const created = await page.request.post("/api/v1/models", {
    headers: { "X-CSRF-Token": auth.csrf_token },
    data: {
      name: "browser-pronunciada",
      capability: "pronunciation",
      adapter: "local.pronunciada.pronunciation",
      device: "cpu",
      enabled: true,
      config: { model_path: "pronunciation/browser-fixture" },
    },
  });
  expect(created.status()).toBe(201);
  let transcriptions = 0;
  page.on("request", (request) => {
    if (request.url().endsWith("/v1/audio/transcriptions")) transcriptions++;
  });
  await page.goto("/playground?model=browser-pronunciada");
  await page.getByLabel("目标汉字").fill("妈");
  await page.getByRole("button", { name: "开始录音", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("正在录音 · 1");
  await page.getByRole("button", { name: "停止录音", exact: true }).click();
  await expect(page.getByLabel("录音或上传音频预览")).toBeVisible();
  await page.getByRole("button", { name: "评估发音", exact: true }).click();
  await expect(page.getByText("发音评分 75%", { exact: false })).toBeVisible();
  await expect(
    page.getByText("目标 一声 · 听到 三声 · 声调评分 25%", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByText("模型识别的声调与目标声调不同，可以再读一次。"),
  ).toBeVisible();
  await page.getByText("英语", { exact: true }).click();
  await expect(page.getByRole("radio", { name: "英语" })).toBeChecked();
  const english = page.getByLabel("目标英文");
  await expect(english).toBeEmpty();
  await expect(page.getByText(/目标 一声/)).toHaveCount(0);
  await english.fill("Hello你好");
  await expect(page.getByText(/至少包含一个英文字母/)).toBeVisible();
  await english.fill("Hello!");
  await page.getByRole("button", { name: "评估发音", exact: true }).click();
  await expect(page.getByText(/流利度 85% · 完整度 100%/)).toBeVisible();
  await expect(page.getByText(/重音 80%/)).toBeVisible();
  await expect(page.getByText("/h/ 90%")).toBeVisible();
  await page.getByText("普通话", { exact: true }).click();
  await expect(page.getByLabel("目标汉字")).toBeEmpty();
  expect(transcriptions).toBe(0);
});
