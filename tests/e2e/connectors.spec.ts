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
    "第七关只读授权、故障恢复、真实日历查询与 MCP " + width,
    async ({ page }) => {
      await openDemo(page, "07-connectors", width);
      await button(page, "提交验收").click();
      await expect(area(page)).toHaveAttribute("aria-invalid", "true");
      await button(page, "暂不允许").click();
      await expect(area(page)).toContainText("你拒绝了访问");
      await button(page, "允许只读访问").click();
      await button(page, "检查连接").click();
      await expect(area(page)).not.toContainText("操作已核对");
      await area(page)
        .getByText(/选做 · .*连接中断/)
        .click();
      await button(page, "模拟连接中断").click();
      await button(page, "重新授权只读").click();
      await button(page, "检查连接").click();
      await send(page, "请查日历，课程汇报在什么时候，在哪里？");
      await expect(area(page)).toContainText("日历 API 回执");
      await area(page)
        .getByText(/选做 · 试试 MCP/)
        .click();
      await button(page, "切换到 MCP").click();
      await expect(area(page)).toContainText("当前使用 MCP");
      await send(page, "用 MCP 查同一场汇报的时间和地点。");
      await expect(area(page)).toContainText("MCP 回执");
      await area(page)
        .getByText("查看服务记录", { exact: true })
        .last()
        .click();
      await expect(area(page)).toContainText("tools/call");
      await screenshot(page, "07-calendar-" + width);
      await review(
        page,
        "检查只说明能连通。查询回执有课程汇报的时间和研讨室 302，才证明读到了日程。",
      );
    },
  );
}
