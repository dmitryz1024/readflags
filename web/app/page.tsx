"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState, type CSSProperties, type FormEvent } from "react";
import { BookCard } from "../components/BookCard";
import {
  ApiError,
  getMoods,
  getRecommendations,
  joinWaitlist,
  sendFeedback,
  trackEvent,
  type Mood,
  type MoodId,
  type Recommendation,
  type RecommendationInput,
  type Verdict,
} from "../lib/api";
import { bindings, flagHeight } from "../lib/signals";

const networkError = "Не получилось. Проверь связь и попробуй ещё раз.";
const moodTextLimit = 300;

type Selection =
  | { status: "start" }
  | { status: "loading" }
  | { status: "result"; recommendation: Recommendation }
  | { status: "error"; input: RecommendationInput; message?: string };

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
      <dialog ref={dialog} className="sheet-dialog" aria-labelledby="subscribe-title">
        <span className="dialog-ribbon" aria-hidden="true" />
        <div className="dialog-head">
          <h2 id="subscribe-title">Подписка скоро запустится</h2>
          <button className="button secondary icon" type="button" aria-label="Закрыть" onClick={() => dialog.current?.close()}>
            <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13" stroke="currentColor" strokeWidth="2" /></svg>
          </button>
        </div>
        <p ref={confirmation} tabIndex={-1} role="status" className={status === "done" ? "dialog-done" : "sr-only"}>
          {status === "done" ? "Готово, напишем, когда запустимся." : ""}
        </p>
        {status !== "done" && (
          <form onSubmit={submit} className="dialog-form">
            <p>Оставь почту, и первый месяц будет бесплатным.</p>
            <label className="field-label">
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
            <div className="consent">
              <label>
                <input id="waitlist-consent" type="checkbox" required disabled={pending} checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                <span>Согласен на обработку персональных данных</span>
              </label>
              <Link href="/privacy" target="_blank" rel="noopener">Политика обработки данных</Link>
            </div>
            {status === "invalid-email" && <p role="alert" className="error-text">Проверь адрес почты</p>}
            {status === "error" && <p role="alert" className="error-text">{networkError}</p>}
            <button className="button primary" type="submit" disabled={!consent || !email || pending}>
              {pending ? "Отправляем…" : "Жду запуска"}
            </button>
          </form>
        )}
      </dialog>
    </>
  );
}

/** Состояние загрузки в стиле концепции: пустые книги, над ними по очереди встают флажки. */
function LoadingShelf() {
  return (
    <div className="shelf-loading" aria-hidden="true">
      {[0, 1, 2].map((book) => (
        <div key={book} className="ghost" style={{ "--i": book } as CSSProperties}>
          <div className="flags">
            {[3, 1, 4, 2, 5].map((value, flag) => (
              <span key={flag} className="flag" style={{ "--h": `${flagHeight(value)}px`, "--f": flag } as CSSProperties} />
            ))}
          </div>
          <div className="ghost-cover" />
        </div>
      ))}
    </div>
  );
}

export default function Home() {
  const [moods, setMoods] = useState<Mood[]>();
  const [moodsError, setMoodsError] = useState(false);
  const [text, setText] = useState("");
  const [selection, setSelection] = useState<Selection>({ status: "start" });
  const [chosenMood, setChosenMood] = useState<MoodId>();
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
  const covers = useMemo(() => (result ? bindings(result.books) : []), [result]);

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
    if (selection.status === "result") resultHeading.current?.focus({ preventScroll: true });
    if (selection.status === "error") retryButton.current?.focus();
    if (selection.status === "result" || selection.status === "loading") {
      // Подборка ниже первого экрана: показываем её, а не оставляем пользователя у кнопок.
      const anchor = document.getElementById("result");
      if (anchor) {
        const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        window.scrollTo({ top: anchor.getBoundingClientRect().top + window.scrollY - 16, behavior: reduce ? "auto" : "smooth" });
      }
    }
  }, [selection]);

  useEffect(() => {
    if (verdict && document.activeElement === document.body) feedbackStatus.current?.focus();
  }, [verdict]);

  async function recommend(input: RecommendationInput) {
    if (choosing.current || voting.current) return;

    choosing.current = true;
    trackVisit();
    setChosenMood(input.mood_id ?? undefined);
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
    setChosenMood(undefined);
    setText("");
    window.scrollTo({ top: 0 });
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
      <section className="chooser" aria-labelledby="mood-title">
        <div className="chooser-book">
          <h1 id="mood-title" ref={start} tabIndex={-1}>Какую книгу тебе сейчас хочется?</h1>
          <p className="lede">Вытяни закладку с настроением. Мы подберём три книги и заранее покажем их сигналы: тон, темп, напряжение.</p>
          <form className="free-text" onSubmit={(event) => {
            event.preventDefault();
            if (trimmedText) void recommend({ text: trimmedText });
          }}>
            <label htmlFor="mood-text">Или опиши своими словами</label>
            <div className="free-text-row">
              <input
                id="mood-text"
                className="field"
                placeholder="Что-то светлое"
                value={text}
                disabled={controlsDisabled}
                onChange={(event) => setText(Array.from(event.currentTarget.value).slice(0, moodTextLimit).join(""))}
              />
              <button className="button on-cloth" type="submit" disabled={!trimmedText || controlsDisabled}>Подобрать</button>
            </div>
          </form>
        </div>

        {moods ? (
          <div className="mood-flags" role="group" aria-label="Настроения">
            {moods.map((mood) => (
              <button
                key={mood.id}
                className="mood-flag"
                aria-pressed={chosenMood === mood.id}
                disabled={controlsDisabled}
                onClick={() => void recommend({ mood_id: mood.id })}
              >
                <span className="mood-flag-face">{mood.label}</span>
              </button>
            ))}
          </div>
        ) : moodsError ? (
          <div className="mood-flags mood-flags-error">
            <p role="alert">Не получилось загрузить настроения.</p>
            <button className="button secondary" disabled={controlsDisabled} onClick={() => void loadMoods()}>Загрузить ещё раз</button>
          </div>
        ) : (
          <div className="mood-flags">
            <p role="status" className="muted">Достаём закладки…</p>
          </div>
        )}
      </section>

      <div id="result" className="result-anchor">
        <p role="status" className={pending ? "loading-caption" : "sr-only"}>
          {pending ? "Подбираем книги и расставляем флажки" : ""}
        </p>
        {pending && <LoadingShelf />}

        {selection.status === "error" && (
          <div className="notice">
            <p id="recommendation-error" role="alert">{selection.message ? `${selection.message} Попробуй другое настроение.` : networkError}</p>
            {selection.message
              ? <button ref={retryButton} className="button secondary" aria-describedby="recommendation-error" onClick={reset}>Другое настроение</button>
              : <button ref={retryButton} className="button secondary" aria-describedby="recommendation-error" onClick={() => void recommend(selection.input)}>Повторить</button>}
          </div>
        )}

        {result && (
          <section className="results" aria-labelledby="result-title">
            <header className="results-head">
              <div>
                <h2 id="result-title" ref={resultHeading} tabIndex={-1}>Три книги под настроение</h2>
                <p className="understood">Поняли так: {result.understood_as}</p>
              </div>
              <p className="legend">
                <span className="legend-flags" aria-hidden="true"><i /><i /><i /><i className="red" /></span>
                Флажки над обложкой — сигналы книги: чем выше, тем сильнее. Красный — повод насторожиться.
              </p>
            </header>

            <div className="shelf">
              {result.books.map((book, index) => (
                <BookCard
                  key={book.id}
                  book={book}
                  binding={covers[index]}
                  index={index}
                  onWhereClick={() => void trackEvent("where_click", result.request_id).catch(() => undefined)}
                />
              ))}
            </div>

            <div className="after-shelf">
              <div className="feedback">
                <p ref={feedbackStatus} tabIndex={-1} role="status" className={verdict || feedbackPending ? "feedback-status" : "sr-only"}>
                  {verdict ? "Спасибо!" : feedbackPending ? "Отправляем оценку…" : ""}
                </p>
                {verdict ? (
                  verdict === "miss" && <button className="button secondary" onClick={reset}>Попробовать другое настроение</button>
                ) : (
                  <>
                    <h3>Попали в настроение?</h3>
                    {feedbackError && <p role="alert" className="error-text">{networkError}</p>}
                    <div className="button-row">
                      <button className="button secondary" disabled={feedbackPending} onClick={() => void rate("hit")}>Попало</button>
                      <button className="button secondary" disabled={feedbackPending} onClick={() => void rate("miss")}>Не попало</button>
                    </div>
                  </>
                )}
              </div>
              <div className="offer">
                <h3>Безлимит подборок и личная полка</h3>
                <Subscription key={result.request_id} requestId={result.request_id} />
              </div>
              <button className="button link" onClick={reset} disabled={feedbackPending}>Другое настроение</button>
            </div>
          </section>
        )}
      </div>
    </>
  );
}
