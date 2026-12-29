"use client";
import { use, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, BookOpen, CheckCircle2 } from "lucide-react";
import { api, allPages, pathId } from "@/lib/api";
import type { Attempt, Lesson, Schema } from "@/lib/types";
import {
  ErrorBox,
  Heading,
  Loading,
  Markdown,
  useAction,
} from "@/components/ui";
export default function LessonPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const query = useSearchParams();
  const version = query.get("version");
  const profile = query.get("profile");
  return (
    <LessonContent
      key={`${id}/${version}/${profile}`}
      id={id}
      version={version}
      profile={profile}
    />
  );
}
function LessonContent({
  id,
  version,
  profile,
}: {
  id: string;
  version: string | null;
  profile: string | null;
}) {
  const router = useRouter();
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [attempts, setAttempts] = useState<Attempt[]>([]);
  const [demo, setDemo] = useState(false);
  const [needsModel, setNeedsModel] = useState<boolean | null>(null);
  const action = useAction();
  const [latestVersion, setLatestVersion] = useState<string | null>(null);
  function load() {
    void action.act(async () => {
      const [l, a, m, catalog] = await Promise.all([
        api<Lesson>(
          `/lessons/${pathId(id)}${version ? `?version=${encodeURIComponent(version)}` : ""}`,
        ),
        allPages<Attempt>(`/attempts?lesson_id=${pathId(id)}`),
        api<Schema["Me"]>("/me"),
        version ? api<Schema["LessonList"]>("/lessons") : null,
      ]);
      setLatestVersion(
        catalog?.items.find((item) => item.id === id)?.version ?? l.version,
      );
      setLesson(l);
      setAttempts(a);
      setDemo(m.capabilities.demo_enabled);
    });
  }
  useEffect(load, [id, version]);
  useEffect(() => {
    const controller = new AbortController();
    void api<Schema["ProfileList"]>("/model-profiles", {
      signal: controller.signal,
    })
      .then(({ items }) => {
        if (!controller.signal.aborted)
          setNeedsModel(
            !items.some(
              (p) =>
                p.credential_status === "configured" &&
                p.connection_check.status === "passed",
            ),
          );
      })
      .catch(() => {
        /* The free introduction stays available offline. */
      });
    return () => controller.abort();
  }, [profile]);
  function start(mode: "live" | "demo") {
    void action.act(async () => {
      if (!lesson) return;
      const a = await api<Attempt>("/attempts", {
        method: "POST",
        idempotent: true,
        body: {
          lesson_id: lesson.id,
          lesson_version: lesson.version,
          mode,
        } satisfies Schema["AttemptCreate"],
      });
      router.push(
        `/practice/${pathId(a.id)}${mode === "live" && profile ? `?profile=${pathId(profile)}` : ""}`,
      );
    });
  }
  const recent = attempts.find(
    (a) => a.status === "active" && a.lesson_version === lesson?.version,
  );
  return (
    <>
      <Link className="back-link" href="/">
        <ArrowLeft size={15} />
        全部课程
      </Link>
      <ErrorBox error={action.error} retry={lesson ? undefined : load} />
      {!lesson ? (
        !action.error && <Loading />
      ) : (
        <>
          {latestVersion !== lesson.version && (
            <div className="notice warning">
              正在阅读旧版 {lesson.version}，沿用原验收规则。
              <Link
                href={`/lessons/${pathId(lesson.id)}${profile ? `?profile=${pathId(profile)}` : ""}`}
              >
                查看最新版 {latestVersion} 的导读 →
              </Link>
            </div>
          )}
          <Heading
            eyebrow={`EXPERIMENT ${String(lesson.order).padStart(2, "0")} / 阅读导读`}
            title={lesson.title}
            description="无需配置模型即可阅读"
          />
          <div className="intro-layout">
            <article className="panel intro-content">
              <span className="reading-tag">
                <BookOpen size={16} /> 花一点时间，先认识这件事
              </span>
              <Markdown
                text={lesson.intro_markdown.replace(/^# [^\r\n]*\r?\n+/, "")}
              />
            </article>
            <aside className="intro-aside">
              <section className="panel">
                <div className="eyebrow">你将完成</div>
                <h2>本关的实践目标</h2>
                <ul className="criteria">
                  {lesson.completion_criteria.map((c) => (
                    <li key={c}>
                      <CheckCircle2 size={17} />
                      <span>{c}</span>
                    </li>
                  ))}
                </ul>
                <p className="muted small">
                  {lesson.assessment_policy
                    ? "正式通关需要完成操作，并用自己的话解释核对结果。"
                    : "这份旧版实训沿用创建时的验收标准。"}
                </p>
                {recent ? (
                  <Link
                    className="button full"
                    href={`/practice/${pathId(recent.id)}${recent.mode === "live" && profile ? `?profile=${pathId(profile)}` : ""}`}
                  >
                    继续{recent.mode === "demo" ? "演示" : ""}实训{" "}
                    <ArrowRight size={16} />
                  </Link>
                ) : (
                  <button
                    className="button full"
                    disabled={action.busy}
                    onClick={() => start("live")}
                  >
                    开始实训 <ArrowRight size={16} />
                  </button>
                )}
                {recent?.mode === "demo" && (
                  <button
                    className="button secondary full"
                    disabled={action.busy}
                    onClick={() => start("live")}
                  >
                    开始正式实训 <ArrowRight size={16} />
                  </button>
                )}
                <p className="small muted">
                  开始不会调用模型。进入后可随时回看导读。
                </p>
                {demo && (
                  <button
                    className="text-button"
                    disabled={action.busy}
                    onClick={() => start("demo")}
                  >
                    先试试无 Key 演示（不计正式通过）
                  </button>
                )}
              </section>
              {needsModel && (
                <div className="intro-tip">
                  <strong>第一次设置模型？</strong>
                  <p>
                    先读任务也可以。正式发送前，用自己的 API Key
                    选好模型并检查连接。
                  </p>
                  <Link
                    href={
                      version
                        ? "/settings"
                        : "/settings?returnTo=" +
                          encodeURIComponent("/lessons/" + id)
                    }
                  >
                    查看模型设置 →
                  </Link>
                </div>
              )}
            </aside>
          </div>
        </>
      )}
    </>
  );
}
