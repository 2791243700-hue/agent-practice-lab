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
  test("第八关选定资料、引用上下文和证据不足 " + width, async ({ page }) => {
    await openDemo(page, "08-retrieval", width);
    await button(page, "去选择材料").click();
    await page.getByRole("checkbox", { name: /旧版/ }).check();
    await page.getByRole("checkbox", { name: /海报/ }).check();
    await button(page, "保存下一轮设置").click();
    await send(page, "怎么预约，要留几天？");
    await expect(area(page)).toContainText("与现行规定不符");
    await page.getByRole("checkbox", { name: /现行版/ }).check();
    await button(page, "保存下一轮设置").click();
    await send(page, "预订实验室要预留多少工作日？请附出处。");
    await area(page)
      .getByText(/打开引用 · 实验室手册 · 现行版/)
      .click();
    await area(page).getByText("查看上下文", { exact: true }).click();
    await expect(area(page)).toContainText("周末和节假日不算工作日");
    await button(page, "已核对原文").click();
    await expect(area(page)).toContainText("另发一轮");
    await send(page, "手册允许我带几位访客？找不到请先问管理员。");
    await expect(area(page)).toContainText("依据不足");
    await screenshot(page, "08-sources-" + width);
    await review(
      page,
      "看现行手册第二条，实验室提前 2 个工作日。登记条款没写人数，需向管理员问清。",
    );
  });
}
