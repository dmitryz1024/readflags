"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ApiError,
  getMoods,
  getRecommendations,
  joinWaitlist,
  sendFeedback,
  trackEvent,
  type Mood,
  type Recommendation,
  type RecommendationInput,
  type Verdict,
} from "../lib/api";

const networkError = "Не получилось, попробуй ещё раз";
const moodTextLimit = 300;

type Selection =
  | { status: "start" }
  | { status: "loading" }
  | { status: "result"; recommendation: Recommendation }
  | { status: "error"; input: RecommendationInput; message?: string };

function BookCover({ title, url }: { title: string; url: string | null }) {
  const [unavailable, setUnavailable] = useState(false);
  const initials = title.trim().split(/\s+/, 2).map((word) => word[0]).join("");

  return (
    <div className="grid h-24 w-17 place-items-center overflow-hidden rounded-md bg-violet-100 text-lg font-extrabold text-violet-900">
      {url && !unavailable
        ? <img src={url} alt="" className="h-full w-full object-cover" onError={() => setUnavailable(true)} />
        : <span aria-hidden="true" className="uppercase">{initials}</span>}
    </div>
  );
}

function Subscription({ requestId }: { requestId: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const confirmation = useRef<HTMLParagraphElement>(null);
  const submitting = useRef(false);
  const [email, setEmail] = useState("");
  const [consent, setConsent] = useState(false);
  const [status, setStatus] = useState<"idle" | "pending" | "done" | "error" | "invalid-email">("idle");
  const pending = status === "pending";

  useEffect(() => {
    if (status === "done" && dialog.current?.open && document.activeElement === document.body) {
      confirmation.current?.focus();
    }
  }, [status]);

  function open() {
    const modal = dialog.current;
    if (!modal || modal.open) return;

    modal.showModal();
    void trackEvent("subscribe_click", requestId).catch(() => undefined);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || !consent || !event.currentTarget.checkValidity()) return;

    submitting.current = true;
    setStatus("pending");
    try {
      await joinWaitlist(email.trim(), consent);
      setEmail("");
      setStatus("done");
    } catch (error) {
      setStatus(error instanceof ApiError && error.status === 422 ? "invalid-email" : "error");
    } finally {
      submitting.current = false;
    }
  }

  return (
    <>
      <button className="button primary" type="button" aria-haspopup="dialog" onClick={open}>
        Подписка 99 ₽/мес
      </button>
      <dialog ref={dialog} className="panel subscribe-dialog" aria-labelledby="subscribe-title">
        <div className="flex items-start justify-between gap-3">
          <h2 id="subscribe-title" className="text-xl font-extrabold">Подписка скоро запустится</h2>
          <button className="button shrink-0" type="button" aria-label="Закрыть" onClick={() => dialog.current?.close()}>×</button>
        </div>
        <p ref={confirmation} tabIndex={-1} role="status" className={status === "done" ? "mt-4" : "sr-only"}>
          {status === "done" ? "Готово, напишем" : ""}
        </p>
        {status !== "done" && (
          <form onSubmit={submit} className="mt-3 grid gap-4">
            <p>Оставь почту, и первый месяц будет бесплатным.</p>
            <label className="grid gap-1 font-semibold">
              Почта
              <input
                className="field"
                type="email"
                autoComplete="email"
                required
                disabled={pending}
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value);
                  if (status === "invalid-email") setStatus("idle");
                }}
              />
            </label>
            <div className="text-sm">
              <label className="flex min-h-11 items-center gap-2">
                <input id="waitlist-consent" className="size-4 shrink-0 accent-(--accent)" type="checkbox" required disabled={pending} checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                <span>Согласен на обработку персональных данных</span>
              </label>
              <Link className="ml-6 underline" href="/privacy" target="_blank" rel="noopener">Политика обработки данных</Link>
            </div>
            {status === "invalid-email" && <p role="alert">Проверь адрес электронной почты</p>}
            {status === "error" && <p role="alert">{networkError}</p>}
            <button className="button primary" type="submit" disabled={!consent || !email || pending}>
              {pending ? "Отправляем…" : "Жду запуска"}
            </button>
          </form>
        )}
      </dialog>
    </>
  );
}

export default function Home() {
  const [moods, setMoods] = useState<Mood[]>();
  const [moodsError, setMoodsError] = useState(false);
  const [text, setText] = useState("");
  const [selection, setSelection] = useState<Selection>({ status: "start" });
  const [verdict, setVerdict] = useState<Verdict>();
  const [feedbackPending, setFeedbackPending] = useState(false);
  const [feedbackError, setFeedbackError] = useState(false);
  const loadingMoods = useRef(false);
  const choosing = useRef(false);
  const voting = useRef(false);
  const visit = useRef<"idle" | "pending" | "sent">("idle");
  const start = useRef<HTMLHeadingElement>(null);
  const resultHeading = useRef<HTMLHeadingElement>(null);
  const retryButton = useRef<HTMLButtonElement>(null);
  const feedbackStatus = useRef<HTMLParagraphElement>(null);
  const pending = selection.status === "loading";
  const result = selection.status === "result" ? selection.recommendation : undefined;
  const controlsDisabled = pending || feedbackPending;
  const trimmedText = text.trim();

  function trackVisit() {
    if (visit.current !== "idle") return;

    visit.current = "pending";
    void trackEvent("page_view").then(
      () => { visit.current = "sent"; },
      () => { visit.current = "idle"; },
    );
  }

  async function loadMoods() {
    if (loadingMoods.current) return;

    loadingMoods.current = true;
    trackVisit();
    setMoodsError(false);
    try {
      setMoods(await getMoods());
    } catch {
      setMoodsError(true);
    } finally {
      loadingMoods.current = false;
    }
  }

  useEffect(() => {
    void loadMoods();
  }, []);

  useEffect(() => {
    if (selection.status === "result") resultHeading.current?.focus();
    if (selection.status === "error") retryButton.current?.focus();
  }, [selection]);

  useEffect(() => {
    if (verdict && document.activeElement === document.body) feedbackStatus.current?.focus();
  }, [verdict]);

  async function recommend(input: RecommendationInput) {
    if (choosing.current || voting.current) return;

    choosing.current = true;
    trackVisit();
    setSelection({ status: "loading" });
    setVerdict(undefined);
    setFeedbackError(false);
    try {
      const recommendation = await getRecommendations(input);
      setSelection({ status: "result", recommendation });
    } catch (error) {
      // 503 означает «под эти условия нет трёх книг»: повтор не поможет, нужен другой запрос.
      const message = error instanceof ApiError && error.status === 503 ? error.message : undefined;
      setSelection({ status: "error", input, message });
    } finally {
      choosing.current = false;
    }
  }

  function reset() {
    setSelection({ status: "start" });
    setText("");
    start.current?.focus();
  }

  async function rate(nextVerdict: Verdict) {
    if (!result || voting.current) return;

    voting.current = true;
    setFeedbackPending(true);
    setFeedbackError(false);
    try {
      await sendFeedback(result.request_id, nextVerdict);
      setVerdict(nextVerdict);
    } catch {
      setFeedbackError(true);
    } finally {
      voting.current = false;
      setFeedbackPending(false);
    }
  }

  return (
    <>
      <section className="panel mx-auto max-w-3xl p-5 sm:p-9" aria-labelledby="mood-title">
        <h1 id="mood-title" ref={start} tabIndex={-1} className="max-w-[18ch] text-3xl leading-tight font-extrabold tracking-tight sm:text-5xl">
          Какую книгу тебе сейчас хочется?
        </h1>
        {moods ? (
          <div className="mt-6 grid gap-2.5 sm:grid-cols-3">
            {moods.map((mood) => (
              <button key={mood.id} className="button justify-start text-left text-sm" disabled={controlsDisabled} onClick={() => void recommend({ mood_id: mood.id })}>
                {mood.label}
              </button>
            ))}
          </div>
        ) : moodsError ? (
          <div className="mt-6 flex flex-wrap items-center gap-2">
            <p role="alert">{networkError}</p>
            <button className="button" disabled={controlsDisabled} onClick={() => void loadMoods()}>Повторить загрузку настроений</button>
          </div>
        ) : <p role="status" className="mt-6 text-sm text-(--muted)">Загружаем настроения…</p>}
        <form className="mt-6" onSubmit={(event) => {
          event.preventDefault();
          if (trimmedText) void recommend({ text: trimmedText });
        }}>
          <label htmlFor="mood-text" className="mb-2 block text-sm font-bold">Или опиши своими словами</label>
          <div className="grid gap-2 sm:grid-cols-[1fr_auto]">
            <input
              id="mood-text"
              className="field"
              placeholder="Хочу что-то светлое"
              value={text}
              disabled={controlsDisabled}
              onChange={(event) => setText(Array.from(event.currentTarget.value).slice(0, moodTextLimit).join(""))}
            />
            <button className="button primary" type="submit" disabled={!trimmedText || controlsDisabled}>Подобрать</button>
          </div>
        </form>
      </section>

      <p role="status" className={pending ? "mt-8 font-bold" : "sr-only"}>
        {pending ? "Подбираем книги под твоё настроение" : ""}
      </p>
      {pending && (
        <div className="mt-4 grid gap-4 md:grid-cols-3" aria-hidden="true">
          {[1, 2, 3].map((number) => <div key={number} className="panel h-48 bg-violet-50 motion-safe:animate-pulse" />)}
        </div>
      )}
      {selection.status === "error" && (
        <div className="mt-6 flex flex-wrap items-center justify-center gap-2">
          <p id="recommendation-error" role="alert">{selection.message ? `${selection.message} Попробуй другое настроение.` : networkError}</p>
          {selection.message
            ? <button ref={retryButton} className="button" aria-describedby="recommendation-error" onClick={reset}>Другое настроение</button>
            : <button ref={retryButton} className="button" aria-describedby="recommendation-error" onClick={() => void recommend(selection.input)}>Повторить</button>}
        </div>
      )}

      {result && (
        <section className="mt-8" aria-labelledby="result-title">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <h2 id="result-title" ref={resultHeading} tabIndex={-1} className="text-2xl font-extrabold">Твоя подборка</h2>
              <p className="mt-1 text-sm wrap-break-word text-(--muted)">Поняли так: {result.understood_as}</p>
            </div>
            <button className="button" onClick={reset} disabled={feedbackPending}>Другое настроение</button>
          </div>
          <div className="grid gap-4 md:grid-cols-3">
            {result.books.map((book) => (
              <article key={book.id} className="panel flex min-w-0 flex-col gap-3 p-5 wrap-anywhere">
                <BookCover title={book.title} url={book.cover_url} />
                <div>
                  <h3 className="text-lg font-extrabold wrap-break-word">{book.title}</h3>
                  <p className="text-sm text-(--muted)">{book.author}</p>
                </div>
                <ul className="flex flex-wrap gap-1.5">
                  {book.tags.map((tag) => <li key={tag} className="rounded-full bg-violet-50 px-2.5 py-1 text-xs text-violet-900">{tag}</li>)}
                </ul>
                <p className="text-sm leading-relaxed">{book.summary}</p>
                <p className="text-sm"><strong>Почему подойдёт:</strong> {book.why}</p>
                <div className="mt-auto pt-2">
                  <p className="mb-1.5 text-sm font-bold">Где взять</p>
                  <div className="flex flex-wrap gap-2">
                    {book.where.map((place) => (
                      <a key={place.url} className="button text-sm" href={place.url} target="_blank" rel="noopener noreferrer" onClick={() => void trackEvent("where_click", result.request_id).catch(() => undefined)}>{place.name}</a>
                    ))}
                  </div>
                </div>
              </article>
            ))}
          </div>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div className="panel p-5">
              <p ref={feedbackStatus} tabIndex={-1} role="status" className={verdict || feedbackPending ? "font-extrabold" : "sr-only"}>
                {verdict ? "Спасибо!" : feedbackPending ? "Отправляем оценку…" : ""}
              </p>
              {verdict ? (
                verdict === "miss" && <button className="button mt-3" onClick={reset}>Попробовать другое настроение</button>
              ) : (
                <>
                  <h3 className="mb-3 font-extrabold">Попали в настроение?</h3>
                  {feedbackError && <p role="alert" className="mb-2">{networkError}</p>}
                  <div className="flex flex-wrap gap-2">
                    <button className="button" disabled={feedbackPending} onClick={() => void rate("hit")}>Попало</button>
                    <button className="button" disabled={feedbackPending} onClick={() => void rate("miss")}>Не попало</button>
                  </div>
                </>
              )}
            </div>
            <div className="panel p-5">
              <h3 className="mb-3 font-extrabold">Безлимит подборок и личная полка</h3>
              <Subscription key={result.request_id} requestId={result.request_id} />
            </div>
          </div>
        </section>
      )}
    </>
  );
}
