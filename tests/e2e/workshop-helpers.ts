import path from "node:path";
import { expect, type Page } from "../../apps/web/tests/browser";

export const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
export const area = (page: Page) => page.locator("#workshop");

export async function openDemo(page: Page, id: string, width = 1440) {
  await page.setViewportSize({ width, height: 960 });
  await page.goto("/lessons/" + id);
  await page.getByRole("button", { name: /先试试无 Key 演示/ }).click();
  await expect(page).toHaveURL(/\/practice\//);
  await expect(area(page)).toBeVisible();
}

export async function send(page: Page, task: string, wait = true) {
  const before = await page.getByTestId("run-view").count();
  const input = page.getByLabel("任务说明", { exact: true });
  await input.fill(task);
  await expect(button(page, "发送任务")).toBeEnabled();
  await input.press("Control+Enter");
  await expect(page.getByTestId("run-view")).toHaveCount(before + 1);
  if (wait)
    await expect(page.getByTestId("run-view").last()).toContainText(
      "本轮已完成",
      { timeout: 18000 },
    );
}

export async function screenshot(page: Page, name: string) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  if (process.env.LAB_CAPTURE)
    await area(page).screenshot({
      path: path.join(process.env.LAB_CAPTURE, name + ".png"),
      animations: "disabled",
    });
}

export async function review(page: Page, answer: string) {
  await expect(area(page)).toContainText("操作已核对");
  const input = page.locator("#submit textarea").first();
  await input.fill(answer);
  await expect(page.getByText("作答草稿已保存", { exact: true })).toBeVisible();
  await page.reload();
  await expect(input).toHaveValue(answer);
  await expect(area(page)).toContainText("操作已核对");
  await button(page, "提交验收").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("演示检查通过 · 不计正式完成");
  await expect(dialog).not.toContainText("本关已通关");
}
