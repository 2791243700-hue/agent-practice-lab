import { test, expect } from "../../apps/web/tests/browser";

for (const width of [1440, 390]) {
  test(`第五关预演改期，恢复草稿并提交（${width}px）`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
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
    const plan = page.getByRole("region", { name: "计划预演" });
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
    await dialog
      .getByRole("link", { name: "返回课程列表", exact: true })
      .click();
    await expect(page).toHaveURL(/\/$/);
  });
}
