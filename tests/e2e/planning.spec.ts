import { test, expect, type Page } from "../../apps/web/tests/browser";

async function startPlanning(page: Page) {
  await page.goto("/lessons/05-planning");
  await page
    .getByRole("button", { name: "先试试无 Key 演示（不计正式通过）" })
    .click();
  await expect(page).toHaveURL(/\/practice\//);
  await page.getByRole("checkbox", { name: "小组汇报安排" }).check();
  await page
    .getByRole("button", { name: "保存下一轮设置", exact: true })
    .click();
  const submitTask = async (task: string) => {
    await page.getByLabel("任务说明", { exact: true }).fill(task);
    await page.getByRole("button", { name: "发送任务", exact: true }).click();
  };
  await submitTask("请拟定小组汇报计划。");
  return { plan: page.getByRole("region", { name: "计划预演" }), submitTask };
}

for (const width of [1440, 390]) {
  test(`第五关预演改期，恢复草稿并提交（${width}px）`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const { plan, submitTask } = await startPlanning(page);
    await plan.getByRole("button", { name: "预演查共同空档" }).click();
    await plan.getByRole("button", { name: "查看教室变更" }).click();
    await expect(plan.getByText("A301 已不可用，B204 可用。")).toBeVisible();
    await expect(
      plan.getByRole("button", { name: "预演预约教室" }),
    ).toHaveCount(0);
    const input = page.getByLabel("任务说明", { exact: true });
    await plan.getByRole("button", { name: "返回任务输入" }).click();
    await expect(input).toBeFocused();
    await submitTask("保留已确认的共同空档，改用 B204，预约后再通知。");
    await plan.getByRole("button", { name: "预演预约教室" }).click();
    await plan.getByRole("button", { name: "预演通知组员" }).click();
    await expect(plan.getByText("已在练习中通知组员前往 B204。")).toBeVisible();
    const tips = page.getByRole("region", { name: "本轮学习建议" }).last();
    await tips.getByRole("button", { name: "Tips · 本轮学习建议" }).click();
    await expect(tips.getByText("本关核对提示 · 不调用模型")).toBeVisible();
    await expect(tips).toContainText("___");
    const answer = page.getByRole("textbox", {
      name: "教室变更后，哪一步要重做？哪一步可以保留？为什么？",
    });
    await answer.fill(
      "A301 不再可用，重新预约后才能通知组员；已有共同空档可以保留。",
    );
    await expect(
      page.getByText("作答草稿已保存", { exact: true }),
    ).toBeVisible();
    await page.reload();
    await expect(answer).toHaveValue(/共同空档可以保留/);
    await expect(plan.getByText("已在练习中通知组员前往 B204。")).toBeVisible();
    await page.getByRole("button", { name: "提交验收", exact: true }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("演示检查通过");
    await dialog.getByRole("link", { name: "下一关", exact: true }).click();
    await expect(page).toHaveURL(/\/lessons\/06-memory/);
  });
}

test("第五关直接使用预演结果，遇到版本冲突时读取最新状态", async ({ page }) => {
  const { plan } = await startPlanning(page);
  const findTime = plan.getByRole("button", { name: "预演查共同空档" });
  await expect(findTime).toBeEnabled();

  const attemptId = new URL(page.url()).pathname.split("/").at(-1);
  const endpoint = "/api/v1/attempts/" + attemptId + "/activity";
  const requests: string[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (path === endpoint || path === endpoint + "/actions")
      requests.push(request.method());
  });

  const [advance] = await Promise.all([
    page.waitForResponse(
      (response) => new URL(response.url()).pathname === endpoint + "/actions",
    ),
    findTime.click(),
  ]);
  expect(advance.ok()).toBe(true);
  const { revision } = await advance.json();
  const reveal = plan.getByRole("button", { name: "查看教室变更" });
  await expect(reveal).toBeEnabled();

  const updatedElsewhere = await page.request.post(endpoint + "/actions", {
    headers: {
      Origin: new URL(page.url()).origin,
      "Idempotency-Key": crypto.randomUUID(),
    },
    data: {
      expected_revision: revision,
      action: { kind: "reveal_room_change" },
    },
  });
  expect(updatedElsewhere.ok()).toBe(true);
  expect(requests).toEqual(["POST"]);

  await reveal.click();
  await expect(plan.getByRole("alert")).toContainText("REVISION_CONFLICT");
  await expect(plan.getByText("A301 已不可用，B204 可用。")).toBeVisible();
  expect(requests).toEqual(["POST", "POST", "GET"]);
});

test("第五关预演响应丢失后恢复已完成的步骤", async ({ page }) => {
  const { plan } = await startPlanning(page);
  await page.route(
    "**/api/v1/attempts/*/activity/actions",
    async (route) => {
      const response = await route.fetch();
      expect(response.ok()).toBe(true);
      await route.abort("connectionreset");
    },
    { times: 1 },
  );

  await plan.getByRole("button", { name: "预演查共同空档" }).click();
  await expect(plan.getByRole("alert")).toContainText("无法连接本地服务");
  await expect(
    plan.getByRole("button", { name: "查看教室变更" }),
  ).toBeEnabled();
});
