import { test, expect } from "../../apps/web/tests/browser";
import {
  area,
  button,
  openDemo,
  review,
  screenshot,
  send,
} from "./workshop-helpers";

for (const width of [1440, 390]) {
  test(
    "第十关从临时失败恢复，刷新后重放不重复投递 " + width,
    async ({ page }) => {
      let runs = 0;
      page.on("request", (r) => {
        if (r.method() === "POST" && r.url().endsWith("/runs")) runs++;
      });
      await openDemo(page, "10-scheduling", width);
      await send(page, "按星期列出本周两项待办，写成一封周报。");
      await button(page, "确认正文并授权模拟投递").click();
      await expect(area(page)).toContainText("07:59");
      await expect(area(page)).toContainText("0 封");
      await button(page, "推进到 08:00").click();
      await expect(area(page)).toContainText("等待自动重试");
      await page.reload();
      await button(page, "推进到 08:01").click();
      await expect(area(page)).toContainText("已确认送达");
      await button(page, "重放同一期").click();
      await expect(area(page)).toContainText("跳过重复写入");
      await area(page)
        .getByText(/打开练习收件箱/)
        .click();
      await expect(area(page)).toContainText("1 封");
      await screenshot(page, "10-recovery-" + width);
      await review(
        page,
        "首投失败后一分钟重试成功，重放沿用同一期编号，查到已有邮件，因此只有一封。",
      );
      expect(runs).toBe(1);
    },
  );
}

test("选做回执丢失时先核查，能找回已经完成的必做记录", async ({ page }) => {
  const calls: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/runs")) calls.push(r.url());
  });
  await openDemo(page, "10-scheduling", 390);
  await send(page, "按星期顺序写一份周报。");
  for (const name of [
    "确认正文并授权模拟投递",
    "推进到 08:00",
    "推进到 08:01",
    "重放同一期",
  ]) {
    await button(page, name).click();
  }
  await expect(area(page)).toContainText("操作已核对");
  await area(page).getByText("查看已确认正文或更换情景").click();
  await button(page, "结束并更换情景").click();
  await button(page, "确认结束本次演练").click();
  await page.getByLabel("演练情景").selectOption("receipt_lost");
  await button(page, "确认正文并授权模拟投递").click();
  await button(page, "推进到 08:00").click();
  await expect(area(page)).toContainText("结果待核对");
  await button(page, "先查收件箱，核对回执").click();
  await expect(area(page)).toContainText("没有再写入");
  await page.reload();
  await button(page, "返回已完成的必做").click();
  await expect(area(page)).toContainText("操作已核对");
  await expect(area(page)).toContainText("跳过重复写入");
  expect(calls).toHaveLength(1);
});
