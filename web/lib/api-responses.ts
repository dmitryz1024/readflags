import type { Book, Mood, Recommendation, Stats } from "./api";

const moodIds = new Set(["comfort", "unwind", "intrigue", "adventure", "think", "calm"]);

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function isCount(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
}

function isMood(value: unknown): value is Mood {
  return isRecord(value) && typeof value.id === "string" && moodIds.has(value.id)
    && typeof value.label === "string" && value.label.trim().length > 0;
}

export function isMoods(value: unknown): value is Mood[] {
  return Array.isArray(value) && value.length === moodIds.size && value.every(isMood)
    && new Set(value.map(({ id }) => id)).size === moodIds.size;
}

function isBook(value: unknown): value is Book {
  return isRecord(value) && typeof value.id === "string" && typeof value.title === "string"
    && typeof value.author === "string" && (value.cover_url === null || typeof value.cover_url === "string")
    && typeof value.summary === "string" && typeof value.why === "string"
    && Array.isArray(value.tags) && value.tags.every((tag) => typeof tag === "string")
    && Array.isArray(value.where) && value.where.every((place) => (
      isRecord(place) && typeof place.name === "string" && typeof place.url === "string"
    ));
}

export function isRecommendation(value: unknown): value is Recommendation {
  return isRecord(value) && typeof value.request_id === "string"
    && typeof value.understood_as === "string" && typeof value.fallback === "boolean"
    && Array.isArray(value.books) && value.books.length === 3 && value.books.every(isBook)
    && new Set(value.books.map(({ id }) => id)).size === 3;
}

function isPercentage(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0;
}

export function isStats(value: unknown): value is Stats {
  return isRecord(value) && isCount(value.visitors) && isCount(value.recommendations) && isCount(value.waitlist)
    && isPercentage(value.visitors_with_recommendation_pct) && isPercentage(value.hit_rate_pct)
    && isPercentage(value.subscribe_click_pct);
}
