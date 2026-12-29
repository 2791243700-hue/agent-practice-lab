import { test, expect, type Page } from "../../apps/web/tests/browser";
import {
  area,
  button,
  openDemo,
  review,
  screenshot,
  send,
} from "./workshop-helpers";

async function approveAndRead(
  page: Page,
  label: "输入 A" | "输入 B" | "个人任务",
) {
  const request = page.getByRole("region", { name: "保存操作授权" }).last();
  await send(page, "请只整理本次材料，保留原文，按设计请求保存。", false);
  await expect(request).toContainText("请检查这次保存请求");
  if (label === "输入 B") {
    await expect(request).toContainText("本人补充");
    await expect(request).not.toContainText("读书报告");
  }
  await button(page, "批准此次保存").click();
  await expect(request).toContainText("已保存 · 工具执行成功");
  await button(page, "打开" + label + " 的文件").click();
  await button(page, "已逐栏核对原值与出处").click();
}
for (const width of [1440, 390]) {
  test(
    "第十一关两份材料独立核对，拒绝不写，暂停后刷新并使用本机实例 " + width,
    async ({ page }) => {
      test.setTimeout(90000);
      await openDemo(page, "11-engineering", width);
      await screenshot(page, "11-design-" + width);
      await button(page, "保存设计").click();
      await page.getByLabel("输入 A · 事项").fill("交读书报告");
      await page.getByLabel("输入 A · 截止时间").fill("周四 17 时");
      await button(page, "检查输入 A").click();
      await send(page, "按设计申请保存。", false);
      await button(page, "拒绝此次保存").click();
      await expect(area(page)).toContainText("你拒绝了保存");
      await expect(button(page, "打开输入 A 的文件")).toHaveCount(0);
      await approveAndRead(page, "输入 A");
      await button(page, "重新打开这一版").click();
      await page.getByLabel("输入 B · 事项").fill("交实验记录");
      await button(page, "检查输入 B").click();
      await expect(area(page)).toContainText("还缺“截止时间”");
      await page.reload();
      await expect(page.getByLabel("输入 B · 事项")).toHaveValue("交实验记录");
      await expect(page.getByLabel("输入 B · 事项")).not.toBeEditable();
      await screenshot(page, "11-pause-" + width);
      await page.getByLabel("输入 B · 截止时间").fill("周五中午");
      await button(page, "确认补充并继续").click();
      await approveAndRead(page, "输入 B");
      await expect(area(page)).toContainText("操作已核对");
      await screenshot(page, "11-compare-" + width);
      if (width === 1440) {
        await area(page)
          .getByText(/选做 · 在本机/)
          .click();
        await button(page, "发布第 1 版到本机").click();
        await expect(area(page)).toContainText("本机实例检查通过");
        await button(page, "换新材料再用一次（本机实例）").click();
        await page.getByLabel("个人任务 · 事项").fill("制作海报");
        await page.getByLabel("个人任务 · 截止时间").fill("下周一");
        await button(page, "让本机实例检查").click();
        await approveAndRead(page, "个人任务");
        await expect(area(page)).toContainText("已读回 artifacts/");
        await button(page, "重启并读回").click();
        await expect(area(page)).toContainText("重启 1 次");
        await button(page, "停止实例").click();
        await expect(area(page)).toContainText("已停止");
      }
      await review(
        page,
        "第二次没写截止时间，必填规则阻止了保存。补充后单独批准，读到的文件写明周五中午来自本人补充，事项是交实验记录。",
      );
      const dialog = page.getByRole("dialog");
      await expect(
        dialog.getByRole("link", { name: "返回课程列表" }),
      ).toBeVisible();
    },
  );
}

test("个人任务自拟栏目、检查来源、版本隔离与规则下载", async ({ page }) => {
  await openDemo(page, "11-engineering", 390);
  await button(page, "自己设计").click();
  await page.getByLabel("设计名称").fill("阅读卡片");
  await page.getByLabel("每次想得到什么").fill("为一段摘录写下书名和出处");
  for (const [i, value] of ["书名", "摘录"].entries()) {
    await page.getByLabel("输入栏 " + (i + 1), { exact: true }).fill(value);
    await page
      .getByLabel("输出栏 " + (i + 1), { exact: true })
      .fill(["出处", "片段"][i]);
  }
  const column = page.getByLabel("输入栏 1", { exact: true });
  await column.fill("书名|出版社");
  await button(page, "保存设计").click();
  await expect(column).toBeFocused();
  await expect(column).toHaveAttribute("aria-invalid", "true");
  await expect(area(page)).toContainText("请改用逗号或顿号");
  await column.fill("书名");
  await page.getByLabel("产物格式").selectOption("table");
  await button(page, "保存设计").click();
  await page.getByLabel("输入 A · 书名").fill("夏天的公园");
  const excerpt = page.getByLabel("输入 A · 摘录");
  await excerpt.fill("一阵|风");
  await button(page, "检查输入 A").click();
  await expect(excerpt).toBeFocused();
  await excerpt.fill("一阵风吹过。");
  await expect(area(page)).not.toContainText("请改用逗号或顿号");
  await button(page, "检查输入 A").click();
  await approveAndRead(page, "输入 A");
  await button(page, "重新打开这一版").click();
  await page.getByLabel("输入 B · 摘录").fill("雨滴落下来。");
  await button(page, "检查输入 B").click();
  await expect(area(page)).toContainText("还缺“书名”");
  await page.getByLabel("输入 B · 书名").fill("冬日的一天");
  await button(page, "确认补充并继续").click();
  await approveAndRead(page, "输入 B");
  await expect(area(page)).toContainText("操作已核对");
  await area(page).getByText("查看这版规则和核对标准").click();
  const downloading = page.waitForEvent("download");
  await page.getByRole("link", { name: /下载本版设计/ }).click();
  const { readFile } = await import("node:fs/promises");
  const config = await readFile(await (await downloading).path(), "utf8");
  expect(JSON.parse(config).format).toBe("table");
  expect(config).not.toContain("夏天的公园");
  expect(config).not.toContain("雨滴落下来");
  await button(page, "修改并另存一版").click();
  await page.getByLabel("设计名称").fill("阅读笔记");
  await button(page, "另存为新版本").click();
  await expect(area(page)).toContainText("阅读笔记 · 第 2 版");
  await expect(area(page)).not.toContainText("操作已核对");
  await page.getByLabel("历史版本").selectOption("1");
  await button(page, "打开所选版本").click();
  await expect(area(page)).toContainText("操作已核对");
  await expect(area(page)).toContainText("冬日的一天");
  await screenshot(page, "11-custom-390");
});
