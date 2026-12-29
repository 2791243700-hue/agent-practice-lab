import { test, expect, type Page } from "../../apps/web/tests/browser";
import { area, button, screenshot, send } from "./workshop-helpers";

const scenarios = {
  "07-connectors":
    "检查连接只说明服务可访问。日历回执有汇报时间和研讨室 302，才说明查到了日程。",
  "08-retrieval":
    "现行手册写着提前两个工作日。只有登记要求，没有人数上限，应询问管理员。",
  "09-collaboration":
    "依据更正单，复核员指出原来的 A301 要改成 B204。修订稿采用了更正，时间仍为周五 15:00。",
  "10-scheduling":
    "首次投递临时失败，一分钟后重试成功。重放同一期识别到已有邮件，收件箱只有一封。",
  "11-engineering":
    "负责人设为必填，第二次缺人名就停下，补上后再批准。读回的第二份文件注明了本人补充，第一份负责人没有带入。",
};
type Lesson = keyof typeof scenarios;

async function create(page: Page, lesson: Lesson) {
  const headers = () => ({
    Origin: "http://127.0.0.1:3100",
    "Idempotency-Key": crypto.randomUUID(),
  });
  const r = await page.request.post("/api/v1/model-profiles/connect", {
    headers: headers(),
    data: {
      provider_id: "openai-compatible",
      api_key: "browser-test-only",
      base_url: "http://127.0.0.1:8101/v1",
      model_id: "browser-scripted-model",
      name: "本地脚本验收 " + lesson,
    },
  });
  expect(r.status()).toBe(201);
  const { profile } = await r.json();
  const check = await page.request.post(
    "/api/v1/model-profiles/" + profile.id + "/check",
    { headers: headers(), data: { expected_revision: profile.revision } },
  );
  expect((await check.json()).connection_check.status).toBe("passed");
  const creation = await page.request.post("/api/v1/attempts", {
    headers: headers(),
    data: { lesson_id: lesson, lesson_version: "1.0.0", mode: "live" },
  });
  expect(creation.status()).toBe(201);
  const { id } = await creation.json();
  await page.goto("/practice/" + id + "?profile=" + profile.id);
  await expect(area(page)).toBeVisible();
  return id as string;
}

async function readFile(page: Page, item: "A" | "B") {
  await button(page, "我已核对本次输入").click();
  await send(page, "只用这次材料填写指定的输出栏，申请批准保存。", false);
  const approval = page.getByRole("region", { name: "保存操作授权" }).last();
  await expect(approval).toContainText("原文第 2 行");
  await expect(approval).toContainText("再确认负责人");
  if (item === "B") {
    await expect(approval).toContainText("本人补充");
    await expect(approval).not.toContainText("小林");
  }
  await button(page, "批准此次保存").click();
  await button(page, "打开输入 " + item + " 的文件").click();
  await button(page, "已逐栏核对原值与出处").click();
}

async function complete(page: Page, lesson: Lesson) {
  switch (lesson) {
    case "07-connectors":
      await button(page, "允许只读访问").click();
      await button(page, "检查连接").click();
      await send(page, "查练习日历，汇报在哪举行，时间是什么？");
      await expect(area(page)).toContainText("研讨室 302");
      break;
    case "08-retrieval":
      await button(page, "去选择材料").click();
      await page.getByRole("checkbox", { name: /现行版/ }).check();
      await button(page, "保存下一轮设置").click();
      await send(page, "查手册并引用原文。实验室要提前多久预约？");
      await area(page)
        .getByText(/打开引用 · 实验室手册 · 现行版/)
        .click();
      await button(page, "已核对原文").click();
      await send(page, "检索手册，能带几位访客？没有依据请说明。");
      await expect(area(page)).toContainText("依据不足");
      break;
    case "09-collaboration": {
      const agree = page.getByRole("checkbox", { name: /最多调用 3 次/ });
      await agree.check();
      await send(page, "起草通知，演示故意未改地点。");
      await expect(area(page)).toContainText("终稿未采用");
      await expect(agree).not.toBeChecked();
      await agree.check();
      await send(page, "根据初稿和有来源的更正修订通知，保留时间。");
      const state = await (
        await page.request.get(
          "/api/v1/attempts/" +
            new URL(page.url()).pathname.split("/").pop() +
            "/activity",
        )
      ).json();
      const run = await (
        await page.request.get("/api/v1/runs/" + state.state.run_id)
      ).json();
      expect(run.usage.model_calls).toBe(3);
      break;
    }
    case "10-scheduling":
      await send(page, "按星期顺序整理本周任务，先给我看。");
      for (const label of [
        "确认正文并授权模拟投递",
        "推进到 08:00",
        "推进到 08:01",
        "重放同一期",
      ]) {
        await button(page, label).click();
      }
      await expect(area(page)).toContainText("跳过重复写入");
      break;
    case "11-engineering":
      await button(page, "会议纪要").click();
      await area(page)
        .getByText(/为自己的任务加几条规则/)
        .click();
      for (const hint of [
        /从本次原文定位出处/,
        /生成之前由我复核/,
        /每周提醒我再用一次/,
        /记住一句固定/,
      ]) {
        await page.getByRole("checkbox", { name: hint }).check();
      }
      await page.getByLabel("固定提醒", { exact: true }).fill("再确认负责人");
      await button(page, "保存设计").click();
      await page.getByLabel("本次原文").fill("本周分工\n制作海报\n小林负责");
      await page.getByLabel("输入 A · 决定").fill("制作海报");
      await page.getByLabel("输入 A · 负责人").fill("小李");
      await button(page, "检查输入 A").click();
      await expect(area(page)).toContainText("原文里找不到");
      await page.getByLabel("输入 A · 负责人").fill("小林");
      await button(page, "检查输入 A").click();
      await readFile(page, "A");
      await button(page, "重新打开这一版").click();
      await page.getByLabel("本次原文").fill("下周分工\n检查音响");
      await page.getByLabel("输入 B · 决定").fill("检查音响");
      await button(page, "检查输入 B").click();
      await page.getByLabel("输入 B · 负责人").fill("小夏");
      await button(page, "确认补充并继续").click();
      await readFile(page, "B");
      await expect(area(page)).toContainText("复用提醒");
      await screenshot(page, "11-personal-rules");
      break;
  }
  await expect(area(page)).toContainText("操作已核对");
}

for (const lesson of Object.keys(scenarios) as Lesson[]) {
  test(
    "正式模式 · 本机脚本模型检查操作证据、复盘与冻结记录 " + lesson,
    async ({ page }) => {
      test.setTimeout(90000);
      await page.setViewportSize({ width: 1440, height: 960 });
      const id = await create(page, lesson);
      await complete(page, lesson);
      await page.reload();
      await expect(area(page)).toContainText("操作已核对");
      const consent = page.getByRole("checkbox", {
        name: /本次模型验收可能产生的费用/,
      });
      if (lesson === "10-scheduling") {
        await consent.check();
        await button(page, "推进到下周一").click();
        await expect(area(page)).toContainText("新的一期首次投递失败");
        await expect(consent).not.toBeChecked();
        await button(page, "推进到 08:01").click();
        await expect(area(page)).toContainText("回看往期投递");
      }
      const dialog = page.getByTestId("submission-dialog");
      for (const ok of [false, true]) {
        await page
          .locator("#submit textarea")
          .first()
          .fill(ok ? scenarios[lesson] : "无关乱填，和本关没有关系。");
        await expect(consent).not.toBeChecked();
        await consent.check();
        const posting = page.waitForResponse(
          (r) =>
            r.url().endsWith("/submissions") && r.request().method() === "POST",
        );
        await button(page, "提交验收").click();
        const response = await posting;
        expect(response.status()).toBe(201);
        const record = await response.json();
        expect(record.passed).toBe(ok);
        expect(record.model_assessment.status).toBe("completed");
        await expect(dialog).toContainText(ok ? "本关已通关" : "本次尚未通过");
        await button(page, "留在当前关卡").click();
      }
      const history = await (
        await page.request.get("/api/v1/attempts/" + id + "/submissions")
      ).json();
      expect(history.items.map((s: { passed: boolean }) => s.passed)).toEqual([
        true,
        false,
      ]);
      if (lesson === "11-engineering") {
        await page.goto("/records");
        await expect(page.getByText(/复用提醒/).first()).toBeVisible();
      }
    },
  );
}
