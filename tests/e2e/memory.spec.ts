import { test, expect } from "../../apps/web/tests/browser";

for (const changeSettings of [false, true]) {
  test(`第六关在另一标签页${changeSettings ? "保存设置并" : ""}切换会话后保留旧标签页的任务`, async ({
    page,
    context,
  }) => {
    await page.goto("/lessons/06-memory");
    await page
      .getByRole("button", { name: "先试试无 Key 演示（不计正式通过）" })
      .click();
    await expect(page).toHaveURL(/\/practice\//);
    await page
      .getByLabel("任务说明", { exact: true })
      .fill("以后按截止日期从早到晚整理待办，仅这一次用表格。");
    await page.getByRole("button", { name: "发送任务", exact: true }).click();
    await page.getByRole("button", { name: "批准此次保存" }).click();
    const nextSession = page.getByRole("button", { name: "开启新会话" });
    await expect(nextSession).toBeEnabled();

    const oldTab = await context.newPage();
    await oldTab.goto(page.url());
    const practice = oldTab.getByRole("region", { name: "记忆练习" });
    await expect(practice).toContainText("当前是第 1 次会话");
    const input = oldTab.getByLabel("任务说明", { exact: true });
    const send = oldTab.getByRole("button", { name: "发送任务", exact: true });
    await input.fill("请整理这三项待办。");
    if (changeSettings) {
      await page.getByRole("checkbox", { name: "三项课程待办" }).check();
      const saved = page.waitForResponse(
        (response) =>
          response.request().method() === "PATCH" &&
          response
            .url()
            .endsWith(
              new URL(page.url()).pathname.replace(
                "/practice/",
                "/api/v1/attempts/",
              ),
            ),
      );
      await page
        .getByRole("button", { name: "保存下一轮设置", exact: true })
        .click();
      expect((await saved).ok()).toBe(true);
    }
    await nextSession.click();
    await expect(page.getByRole("region", { name: "记忆练习" })).toContainText(
      "当前是第 2 次会话",
    );

    const rejected = oldTab.waitForResponse(
      (response) =>
        response.url().endsWith("/api/v1/runs") &&
        response.request().method() === "POST",
    );
    await send.click();
    expect((await rejected).status()).toBe(409);
    await expect(
      oldTab.getByRole("status").filter({ hasText: "任务已保留" }),
    ).toBeVisible();
    await expect(input).toHaveValue("请整理这三项待办。");
    await expect(practice).toContainText("当前是第 2 次会话");
    if (changeSettings)
      await expect(
        oldTab.getByRole("checkbox", { name: "三项课程待办" }),
      ).toBeChecked();

    await send.click();
    await expect(
      practice.getByRole("region", { name: "新会话的结果" }),
    ).toContainText("本轮读取了已批准的长期排序偏好。");
  });
}

for (const width of [1440, 390]) {
  test(`第六关记忆可核对、删除与续做（${width}px）`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/lessons/06-memory");
    await page
      .getByRole("button", { name: "先试试无 Key 演示（不计正式通过）" })
      .click();
    await expect(page).toHaveURL(/\/practice\//);

    const practice = page.getByRole("region", {
      name: "记忆练习",
      exact: true,
    });
    const input = page.getByLabel("任务说明", { exact: true });
    const nextSession = practice.getByRole("button", {
      name: "开启新会话",
      exact: true,
    });
    const send = async (task: string) => {
      await input.fill(task);
      await page.getByRole("button", { name: "发送任务", exact: true }).click();
    };

    await send("以后按截止日期从早到晚整理待办，仅这一次用表格。");
    const permission = page.getByRole("region", {
      name: "保存长期偏好授权",
      exact: true,
    });
    await permission.getByRole("button", { name: "批准此次保存" }).click();
    await expect(
      practice.getByRole("table", { name: "第一次会话的结果" }),
    ).toBeVisible();
    await expect(practice).toContainText("已保存偏好");
    await nextSession.click();
    await expect(input).toBeFocused();
    await send("请整理这三项待办。");

    const recalled = practice.getByRole("region", {
      name: "新会话的结果",
      exact: true,
    });
    await expect(recalled).toContainText("本轮读取了已批准的长期排序偏好。");
    await expect(recalled.getByRole("listitem")).toHaveText([
      "确认课程分工 · 2026-12-11",
      "提交演示草稿 · 2026-12-15",
      "整理小组汇报讲稿 · 2026-12-18",
    ]);
    await page.reload();
    await expect(recalled).toContainText("使用列表。");
    const remove = practice.getByRole("button", { name: "删除排序偏好" });
    await remove.click();
    const confirm = practice.getByRole("group", { name: "确认删除长期偏好" });
    await confirm.getByRole("button", { name: "取消" }).click();
    await expect(practice).toContainText("已保存偏好");
    await remove.click();
    await confirm.getByRole("button", { name: "确认删除偏好" }).click();
    await expect(practice).toContainText("长期偏好已删除");
    await nextSession.click();
    await send("请再次整理这三项待办。");

    const forgot = practice.getByRole("region", {
      name: "删除后的会话结果",
      exact: true,
    });
    await expect(forgot).toContainText("本轮没有读取长期偏好。");
    await expect(forgot.getByRole("listitem").first()).toContainText(
      "整理小组汇报讲稿",
    );
    const tips = page.getByRole("region", { name: "本轮学习建议" }).last();
    await tips.getByRole("button", { name: "Tips · 本轮学习建议" }).click();
    await expect(tips.getByText("本关核对提示 · 不调用模型")).toBeVisible();
    await expect(tips).toContainText("可以比较删除前后的会话。");

    const explanation = page.getByRole("textbox", {
      name: "新会话沿用了什么？表格要求和删除后的偏好各发生了什么？",
    });
    const answer =
      "新会话沿用已批准的排序偏好。表格只在第一次使用。删除后新会话不再读取偏好。";
    await explanation.fill(answer);
    await expect(
      page.getByText("作答草稿已保存", { exact: true }),
    ).toBeVisible();
    await page.reload();
    await expect(explanation).toHaveValue(answer);
    await expect(forgot).toBeVisible();
    await page.getByRole("button", { name: "提交验收", exact: true }).click();
    await expect(page.getByRole("dialog")).toContainText("演示检查通过");
  });
}
