import type { Book, BookProfile, WarningTag } from "./api";

/** Пять флажков над обложкой, всегда в этом порядке. Слова — те же три ступени, что в api/app/engine.py. */
export const SIGNALS = [
  { key: "tone", label: "Тон", words: ["мрачный", "сдержанный", "светлый"] },
  { key: "heaviness", label: "Тяжесть", words: ["лёгкая", "средняя", "тяжёлая"] },
  { key: "pace", label: "Темп", words: ["неспешный", "ровный", "быстрый"] },
  { key: "tension", label: "Напряжение", words: ["спокойное", "умеренное", "сильное"] },
  { key: "depth", label: "Глубина", words: ["развлечение", "есть над чем подумать", "глубокая"] },
] as const;

const warningWords: Record<WarningTag, string> = {
  violence: "жестокость",
  profanity: "мат",
  death_of_loved_one: "смерть близких",
  abuse: "абьюз",
  war: "война",
};

export function signalWord(words: readonly [string, string, string], value: number): string {
  return words[value <= 2 ? 0 : value >= 4 ? 2 : 1];
}

/** Высота флажка в пикселях: 1 → 20, 5 → 68. Шаг 12 px заметен и с проектора. */
export function flagHeight(value: number): number {
  return 8 + 12 * value;
}

/** Поводы для красного флажка. Счастливый или открытый финал не раскрываем: это спойлер. */
export function redFlags(profile: BookProfile): string[] {
  const reasons = profile.warnings.map((tag) => warningWords[tag]);
  if (profile.ending === "sad") reasons.push("грустный финал");
  return reasons;
}

/** FNV-1a: стабильный хэш, чтобы обложка книги не менялась между подборками. */
export function hash(text: string): number {
  let value = 0x811c9dc5;
  for (const char of text) {
    value ^= char.codePointAt(0)!;
    value = Math.imul(value, 0x01000193);
  }
  return value >>> 0;
}

export type Binding = { name: string; bg: string; fg: string };

const dark: Binding[] = [
  { name: "зелёный", bg: "#1E4A3B", fg: "#F2F1EA" },
  { name: "чернильный", bg: "#1D3352", fg: "#F2F1EA" },
  { name: "бордо", bg: "#5B1E26", fg: "#F2F1EA" },
  { name: "сланец", bg: "#39474A", fg: "#F2F1EA" },
];
const light: Binding[] = [
  { name: "охра", bg: "#C9973A", fg: "#16201B" },
  { name: "шалфей", bg: "#B7C4A6", fg: "#16201B" },
  { name: "кость", bg: "#E2DED0", fg: "#16201B" },
];

/**
 * Переплёт по тону: мрачные и сдержанные книги — в тёмном, светлые — в светлом.
 * Внутри подборки цвета не повторяются, иначе три книги сливаются в одну.
 */
export function bindings(books: readonly Book[]): Binding[] {
  const used = new Set<string>();
  return books.map((book) => {
    const tone = book.profile?.tone ?? 3;
    const seed = hash(book.id + book.title);
    const family = tone >= 4 ? light : tone <= 2 ? dark : seed & 1 ? dark : light;
    const pool = [...family, ...(family === dark ? light : dark)];
    for (let step = 0; step < pool.length; step += 1) {
      const candidate = step < family.length
        ? family[(seed + step) % family.length]
        : pool[step];
      if (!used.has(candidate.name)) {
        used.add(candidate.name);
        return candidate;
      }
    }
    return family[seed % family.length];
  });
}

/**
 * Генеративный узор «строки» в системе координат 100×60.
 * Темп — число линий, напряжение — амплитуда зигзага, тяжесть — толщина,
 * хэш названия — шаг, фаза и неровность каждой линии.
 */
export function coverLines(book: Book): { paths: string[]; stroke: number } {
  const profile = book.profile;
  const seed = hash(book.title + book.author);
  const pace = profile?.pace ?? 3;
  const tension = profile?.tension ?? 2;
  const heaviness = profile?.heaviness ?? 3;
  const count = 2 + pace;
  const amplitude = (tension - 1) * 2.4;
  const step = 7 + (seed % 5) * 1.5;
  const phase = ((seed >>> 3) % 10) / 10 * step;
  const gap = 60 / (count + 1);
  const paths: string[] = [];

  for (let line = 0; line < count; line += 1) {
    const y = gap * (line + 1);
    const wobble = amplitude * (0.55 + 0.45 * ((seed >>> (line + 5)) & 1));
    const points: string[] = [];
    for (let x = -step + phase, turn = 0; x <= 100 + step; x += step / 2, turn += 1) {
      const offset = turn % 2 === 0 ? -wobble / 2 : wobble / 2;
      points.push(`${x.toFixed(1)},${(y + offset).toFixed(1)}`);
    }
    paths.push(`M${points.join("L")}`);
  }

  return { paths, stroke: 1 + heaviness * 0.55 };
}

/** Класс размера названия на обложке: длинные названия набираем мельче. */
export function titleSize(title: string): "xl" | "l" | "m" | "s" {
  const length = Array.from(title).length;
  const longestWord = Math.max(...title.split(/\s+/).map((word) => Array.from(word).length));
  // Unbounded широкий: на строку обложки влезает около 80 / (0,8 × размер в cqi) знаков.
  if (length <= 10 && longestWord <= 7) return "xl";
  if (length <= 22 && longestWord <= 9) return "l";
  if (length <= 34 && longestWord <= 11) return "m";
  return "s";
}
