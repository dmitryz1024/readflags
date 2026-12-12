import { isMoods, isProfile, isRecommendation, isStats } from "./api-responses";
import { mockApi } from "./mocks";

export type MoodId = "comfort" | "unwind" | "intrigue" | "adventure" | "think" | "calm";

export type Mood = {
  id: MoodId;
  label: string;
};

export type RecommendationInput =
  | { mood_id: MoodId; text?: null }
  | { mood_id?: null; text: string };

export type Scale = 1 | 2 | 3 | 4 | 5;
export type Ending = "happy" | "bittersweet" | "open" | "sad";
export type WarningTag = "violence" | "profanity" | "death_of_loved_one" | "abuse" | "war";

/** Сигналы книги: шкалы 1–5 и предупреждения. Из них собирается обложка с флажками. */
export type BookProfile = {
  tone: Scale;
  heaviness: Scale;
  pace: Scale;
  tension: Scale;
  comfort: Scale;
  depth: Scale;
  complexity: Scale;
  ending: Ending;
  warnings: WarningTag[];
  themes: string[];
};

export type Book = {
  id: string;
  title: string;
  author: string;
  cover_url: string | null;
  tags: string[];
  summary: string;
  why: string;
  where: { name: string; url: string }[];
  /** Необязательное поле: старый API его не присылает. */
  profile?: BookProfile | null;
};

export type Recommendation = {
  request_id: string;
  understood_as: string;
  fallback: boolean;
  books: [Book, Book, Book];
};

export type Verdict = "hit" | "miss";
export type EventType = "page_view" | "where_click" | "subscribe_click";

export type Stats = {
  visitors: number;
  recommendations: number;
  visitors_with_recommendation_pct: number;
  hit_rate_pct: number;
  subscribe_click_pct: number;
  waitlist: number;
};

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

export const useMocks = process.env.NEXT_PUBLIC_USE_MOCKS === "true";

const sessionKey = "read-flags:session-id";
const defaultError = "Не получилось, попробуй ещё раз";

function timeoutSignal(milliseconds: number): AbortSignal {
  if (typeof AbortSignal.timeout === "function") return AbortSignal.timeout(milliseconds);

  const controller = new AbortController();
  setTimeout(() => controller.abort(), milliseconds);
  return controller.signal;
}

function createUuid(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();

  // При показе по HTTP в локальной сети браузер может не предоставить randomUUID.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
}

function getSessionId(): string {
  const existing = localStorage.getItem(sessionKey);
  if (existing) return existing;

  const sessionId = createUuid();
  localStorage.setItem(sessionKey, sessionId);
  return sessionId;
}

type MockResponse = (sessionId: string) => Response;

async function request(path: string, mock: MockResponse, body?: object): Promise<Response> {
  const session_id = getSessionId();
  let response: Response;

  if (useMocks) {
    response = mock(session_id);
    await new Promise<void>((resolve) => setTimeout(resolve, 1_200));
  } else {
    const baseUrl = process.env.NEXT_PUBLIC_API_URL;
    if (!baseUrl) throw new ApiError(0, defaultError);

    const url = new URL(`${baseUrl.replace(/\/+$/, "")}/api${path}`);
    // Сервер укладывается в 4 с бюджета GigaChat; запас нужен медленному ноутбуку и Wi-Fi на защите.
    const signal = timeoutSignal(path === "/recommendations" ? 10_000 : 8_000);
    // До сверки с Дмитрием: session_id в строке GET, page_view без request_id, «Не попало» = miss.
    if (body) {
      response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...body, session_id }),
        keepalive: path === "/events",
        signal,
      });
    } else {
      url.searchParams.set("session_id", session_id);
      response = await fetch(url, { cache: "no-store", signal });
    }
  }

  if (!response.ok) {
    const error = await response.json().catch(() => null);
    const detail = typeof error?.detail === "string" && error.detail;
    throw new ApiError(response.status, detail || defaultError);
  }

  return response;
}

async function requestJson<T>(
  path: string,
  mock: MockResponse,
  valid: (value: unknown) => value is T,
  body?: object,
): Promise<T> {
  const response = await request(path, mock, body);
  const value: unknown = await response.json();
  if (!valid(value)) throw new ApiError(502, defaultError);
  return value;
}

export function getMoods(): Promise<Mood[]> {
  return requestJson("/moods", mockApi.moods, isMoods);
}

export async function trackEvent(type: EventType, request_id?: string): Promise<void> {
  await request("/events", (sessionId) => mockApi.event(sessionId, type), { type, request_id });
}

export async function getRecommendations(input: RecommendationInput): Promise<Recommendation> {
  const body = typeof input.text === "string" ? { mood_id: null, text: input.text } : input;
  const recommendation = await requestJson(
    "/recommendations",
    (sessionId) => mockApi.recommendations(sessionId, body, `r_${createUuid()}`),
    isRecommendation,
    body,
  );
  // Неизвестный формат профиля (например, новое предупреждение) — показываем обложку без флажков.
  for (const book of recommendation.books) {
    if (book.profile != null && !isProfile(book.profile)) book.profile = null;
  }
  return recommendation;
}

export async function sendFeedback(request_id: string, verdict: Verdict): Promise<void> {
  await request("/feedback", () => mockApi.feedback(request_id, verdict), { request_id, verdict });
}

export async function joinWaitlist(email: string, consent: boolean): Promise<void> {
  if (!consent) throw new ApiError(422, "Подтверди согласие на обработку персональных данных.");
  const body = { email: email.trim(), consent };
  await request("/waitlist", () => mockApi.waitlist(body.email, body.consent), body);
}

export function getStats(): Promise<Stats> {
  return requestJson("/stats", mockApi.stats, isStats);
}
