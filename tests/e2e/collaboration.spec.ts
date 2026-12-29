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
  test("第九关缺来源先暂停，恢复后逐稿核对 " + width, async ({ page }) => {
    await openDemo(page, "09-collaboration", width);
    const consent = page.getByRole("checkbox", { name: /确认开始三阶段演示/ });
    await area(page)
      .getByText(/选做 · 如果建议/)
      .click();
    await button(page, "试试没有出处的建议").click();
    await expect(area(page)).toContainText("复核员看不到更正单");
    await page.getByLabel("任务说明", { exact: true }).fill("检查通知");
    await expect(button(page, "发送任务")).toBeDisabled();
    await consent.check();
    await send(page, "起草通知，请复核地点后修订。");
    await expect(area(page)).toContainText("已在修订前暂停");
    await expect(consent).not.toBeChecked();
    await button(page, "恢复更正单").click();
    await expect(area(page)).toContainText("已恢复更正单");
    await consent.check();
    await send(page, "请根据通知起草、引用更正出处并改写。保留时间。");
    await expect(area(page)).toContainText("操作已核对");
    await expect(area(page).getByRole("listitem").last()).toContainText("B204");
    await screenshot(page, "09-handoff-" + width);
    if (width === 1440) {
      await button(page, "试试没有出处的建议").click();
      await expect(area(page)).not.toContainText("操作已核对");
      await button(page, "恢复更正单").click();
      await expect(area(page)).toContainText("上次完整的三份稿件");
    }
    await review(
      page,
      "复核员根据更正单把 A301 改成 B204，最后一稿写的 B204，时间没有动。",
    );
  });
}
