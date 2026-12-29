// Isolated real API + SDK + local scripted provider. Never uses external credentials.
import { spawn, spawnSync } from "node:child_process";
import { createServer } from "node:http";
import { randomBytes } from "node:crypto";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { workshopMessage } from "./workshop-provider.mjs";
const web = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const root = resolve(web, "../..");
const token = randomBytes(32).toString("hex");
const data = mkdtempSync(resolve(tmpdir(), "agent-school-browser-"));
let advanceStream = null;
const provider = createServer(async (request, response) => {
  if (
    request.url === "/__test/stream/next" &&
    request.method === "POST" &&
    request.headers["x-test-control"] === "browser-test-control"
  ) {
    if (!advanceStream) {
      response.writeHead(409);
      response.end("no active test stream");
      return;
    }
    advanceStream();
    response.writeHead(200);
    response.end("advanced");
    return;
  }
  if (
    request.url === "/__test/restart-backend" &&
    request.method === "POST" &&
    request.headers["x-test-control"] === "browser-test-control"
  ) {
    try {
      await restartBackend();
      response.writeHead(200);
      response.end("ready");
    } catch {
      response.writeHead(503);
      response.end("restart failed");
    }
    return;
  }
  if (
    !["Bearer browser-test-only", "Bearer browser-test-secondary"].includes(
      request.headers.authorization,
    )
  ) {
    response.writeHead(401, { "Content-Type": "application/json" });
    response.end('{"error":{"message":"invalid test credential"}}');
    return;
  }
  if (request.method === "GET") {
    response.writeHead(request.url === "/v1/models" ? 200 : 404, {
      "Content-Type": "application/json",
    });
    response.end(
      JSON.stringify({
        data: [
          { id: "browser-scripted-model" },
          { id: "browser-scripted-alternate" },
        ],
      }),
    );
    return;
  }
  const chunks = [];
  for await (const chunk of request) chunks.push(chunk);
  const body = JSON.parse(Buffer.concat(chunks).toString());
  if (
    body.messages?.some(
      (entry) =>
        entry.role === "system" && entry.content.includes("正式验收员"),
    )
  ) {
    const context = JSON.parse(
      body.messages.find((entry) => entry.role === "user").content,
    );
    const answers = JSON.parse(context.sources["student:answers"]);
    if (answers.explanation?.includes("模拟验收超时")) {
      response.writeHead(503, { "Content-Type": "application/json" });
      response.end('{"error":{"message":"scripted assessment failure"}}');
      return;
    }
    const passed = !answers.explanation?.includes("无关乱填");
    const content = {
      checks: context.rubric.criteria.map((criterion) => ({
        criterion_id: criterion.id,
        passed,
        reason: passed
          ? "解释与原文有具体对应。"
          : "解释没有说明引用与要求的关系。",
        suggestion: passed ? "" : "请结合引用说明新增要求的具体效果。",
        citations: [
          {
            source_id: "student:answers",
            quote: context.sources["student:answers"].slice(0, 100),
          },
        ],
      })),
    };
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end(
      JSON.stringify({
        choices: [
          {
            finish_reason: "stop",
            message: { role: "assistant", content: JSON.stringify(content) },
          },
        ],
        usage: { prompt_tokens: 50, completion_tokens: 80 },
      }),
    );
    return;
  }
  const probe = body.tools?.some((t) => t.function.name === "connection_probe");
  const probeCall = probe && body.messages.at(-1).role !== "tool";
  const message = probeCall
    ? {
        role: "assistant",
        content: null,
        tool_calls: [
          {
            id: "probe-browser",
            type: "function",
            function: { name: "connection_probe", arguments: '{"value":"ok"}' },
          },
        ],
      }
    : {
        role: "assistant",
        content: "已根据课程通知整理两项待办，请核对日期和来源。",
      };
  if (
    !probe &&
    body.messages?.some(
      (entry) =>
        entry.role === "system" && entry.content.includes("学习指导老师"),
    )
  ) {
    message.content = JSON.stringify({
      assessment: "任务结果已给出，仍需核对完成依据。",
      gaps: ["尚未确认结果与本关目标完全一致。"],
      next_steps: ["核对资料与工具结果，再提交验收。"],
    });
  }
  if (body.stream) {
    response.writeHead(200, { "Content-Type": "text/event-stream" });
    const chunk = (delta) => ({
      id: "chat-browser",
      object: "chat.completion.chunk",
      created: 1792220000,
      model: "browser-scripted-model",
      choices: [{ index: 0, delta, finish_reason: null }],
    });
    const workshop = probe ? null : workshopMessage(body);
    if (probe || workshop) {
      const reply = workshop ?? message;
      const delta = reply.tool_calls
        ? { ...reply, tool_calls: [{ index: 0, ...reply.tool_calls[0] }] }
        : reply;
      const end = chunk({});
      end.choices[0].finish_reason = reply.tool_calls ? "tool_calls" : "stop";
      end.usage = {
        prompt_tokens: 20,
        completion_tokens: 12,
        total_tokens: 32,
      };
      response.end(
        `data: ${JSON.stringify(chunk(delta))}\n\ndata: ${JSON.stringify(end)}\n\ndata: [DONE]\n\n`,
      );
      return;
    }
    if (JSON.stringify(body.messages).includes("交互流式测试")) {
      const parts = [1, 2, 3].map(
        (step) =>
          `\n\n### 实时片段${step}\n\n` +
          Array.from(
            { length: 20 },
            (_, index) =>
              `- 第 ${step} 段的第 ${index + 1} 项：这是逐段到达的模型输出，用于检查视野是否跟随最新内容。`,
          ).join("\n") +
          "\n",
      );
      let index = 0;
      const advance = () => {
        if (index < parts.length) {
          response.write(
            `data: ${JSON.stringify(chunk({ role: "assistant", content: parts[index++] }))}\n\n`,
          );
        } else {
          const end = chunk({});
          end.choices[0].finish_reason = "stop";
          end.usage = {
            prompt_tokens: 10,
            completion_tokens: 300,
            total_tokens: 310,
          };
          response.end(`data: ${JSON.stringify(end)}\n\ndata: [DONE]\n\n`);
          if (advanceStream === advance) advanceStream = null;
        }
      };
      advanceStream = advance;
      response.on("close", () => {
        if (advanceStream === advance) advanceStream = null;
      });
      advance();
      return;
    }
    response.write(
      `data: ${JSON.stringify(chunk({ role: "assistant", content: "正在根据课程通知整理。" }))}\n\n`,
    );
    await new Promise((r) => setTimeout(r, 2200));
    if (response.destroyed) return;
    response.write(
      `data: ${JSON.stringify(chunk({ content: message.content }))}\n\n`,
    );
    const end = chunk({});
    end.choices[0].finish_reason = "stop";
    end.usage = { prompt_tokens: 10, completion_tokens: 20, total_tokens: 30 };
    response.end(`data: ${JSON.stringify(end)}\n\ndata: [DONE]\n\n`);
    return;
  }
  const result = {
    id: "chat-browser",
    object: "chat.completion",
    created: 1792220000,
    model: "browser-scripted-model",
    choices: [
      { index: 0, message, finish_reason: probeCall ? "tool_calls" : "stop" },
    ],
    usage: { prompt_tokens: 10, completion_tokens: 5, total_tokens: 15 },
  };
  response.writeHead(200, { "Content-Type": "application/json" });
  response.end(JSON.stringify(result));
});
provider.listen(8101, "127.0.0.1");
const env = {
  ...process.env,
  // Keep local test traffic out of machine-level HTTP proxies.
  HTTP_PROXY: "",
  HTTPS_PROXY: "",
  ALL_PROXY: "",
  http_proxy: "",
  https_proxy: "",
  all_proxy: "",
  NO_PROXY: "127.0.0.1,localhost,::1",
  NEXT_TELEMETRY_DISABLED: "1",
  AGENT_SCHOOL_LOCAL_TOKEN: token,
  AGENT_SCHOOL_DATA: data,
  AGENT_SCHOOL_FRONTEND_ORIGIN: "http://127.0.0.1:3100",
  AGENT_SCHOOL_API_ORIGIN: "http://127.0.0.1:8100",
  AGENT_SCHOOL_DEMO: "1",
  PYTHONUTF8: "1",
};
const python =
  process.env.AGENT_SCHOOL_TEST_PYTHON ??
  resolve(
    root,
    process.platform === "win32"
      ? "apps/api/.venv/Scripts/python.exe"
      : "apps/api/.venv/bin/python",
  );
let stopping = false;
let restarting = false;
function startBackend() {
  return spawn(
    python,
    [
      "-m",
      "uvicorn",
      "agent_school.main:app_factory",
      "--factory",
      "--host",
      "127.0.0.1",
      "--port",
      "8100",
      "--no-access-log",
    ],
    {
      cwd: resolve(root, "apps/api"),
      env,
      stdio: ["ignore", "ignore", "pipe"],
      windowsHide: true,
    },
  );
}
const children = [
  startBackend(),
  spawn(
    process.execPath,
    [
      "node_modules/next/dist/bin/next",
      "start",
      "--hostname",
      "127.0.0.1",
      "--port",
      "3100",
    ],
    { cwd: web, env, stdio: ["ignore", "ignore", "pipe"], windowsHide: true },
  ),
];
function watch(child) {
  child.stderr.on("data", (chunk) => process.stderr.write(chunk));
  child.on("error", () => {
    console.error(
      "Browser test service could not start. Check the API virtual environment and production build.",
    );
    stop(1);
  });
  child.on("exit", (code) => {
    if (!stopping && !restarting) stop(code ?? 1);
  });
}
for (const child of children) watch(child);
function stopChild(child, force = false) {
  if (!child.pid) return;
  if (process.platform === "win32")
    spawnSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
      stdio: "ignore",
      windowsHide: true,
    });
  else child.kill(force ? "SIGKILL" : "SIGTERM");
}
async function restartBackend() {
  restarting = true;
  const old = children[0];
  const exited = new Promise((resolve) => old.once("exit", resolve));
  stopChild(old, true);
  await exited;
  children[0] = startBackend();
  watch(children[0]);
  for (let attempt = 0; attempt < 100; attempt++) {
    try {
      const response = await fetch("http://127.0.0.1:8100/api/v1/health", {
        headers: { "X-Local-Token": token },
      });
      if (response.ok) {
        restarting = false;
        return;
      }
    } catch {}
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  restarting = false;
  throw new Error("restart timeout");
}
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  provider.closeAllConnections();
  provider.close();
  for (const child of children) stopChild(child);
  process.exit(code);
}
process.on("SIGTERM", () => stop());
process.on("SIGINT", () => stop());
