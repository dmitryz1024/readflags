import type { Book, EventType, Mood, Recommendation, RecommendationInput, Stats, Verdict } from "./api";
import { isCount, isRecord } from "./api-responses";

const moods: Mood[] = [
  { id: "comfort", label: "Грустно, хочу утешения" },
  { id: "unwind", label: "Устал, хочу разгрузиться" },
  { id: "intrigue", label: "Скучно, хочу интриги" },
  { id: "adventure", label: "Хочу приключений" },
  { id: "think", label: "Хочу подумать" },
  { id: "calm", label: "Тревожно, хочу спокойствия" },
];

type MockBook = Omit<Book, "cover_url" | "where">;

const bookFixtures: [MockBook, MockBook, MockBook] = [
  {
    id: "demo-1",
    title: "Письма из зимнего сада",
    author: "Вера Летова",
    tags: ["тёплый тон", "неспешно", "дружба"],
    summary: "Вымышленная история для демо. Хозяйка закрытого на зиму сада находит в ящике письма незнакомых людей с просьбами о семенах. Она отвечает каждому и постепенно узнаёт город по маленьким историям о том, как люди заботятся друг о друге. В письмах хватает смешного и трогательного, а напряжение уступает место вниманию к повседневности.",
    why: "Тёплый тон, короткие главы и неспешное действие.",
    profile: {
      tone: 5, heaviness: 1, pace: 2, tension: 1, comfort: 5, depth: 3, complexity: 2,
      ending: "happy", warnings: [], themes: ["дружба", "дом", "природа"],
    },
  },
  {
    id: "demo-2",
    title: "Маршрут вдоль моря",
    author: "Илья Серов",
    tags: ["путешествие", "лёгкий текст", "открытия"],
    summary: "Вымышленная история для демо. У начинающего фотографа есть неделя, чтобы добраться до приморского посёлка по старой карте дедушки. Каждый день приносит остановку в новом месте, разговор с попутчиком и попытку найти знакомый по снимку вид. Короткие эпизоды складываются в дорожную историю о любопытстве, памяти и готовности свернуть с маршрута.",
    why: "Короткие эпизоды, дорожное приключение и лёгкий стиль.",
    profile: {
      tone: 4, heaviness: 3, pace: 4, tension: 2, comfort: 3, depth: 3, complexity: 2,
      ending: "bittersweet", warnings: ["death_of_loved_one"], themes: ["путешествия", "память"],
    },
  },
  {
    id: "demo-3",
    title: "Заметки книжного соседа",
    author: "Лидия Мирная",
    tags: ["добрый юмор", "загадка", "быстрый темп"],
    summary: "Вымышленная история для демо. Библиотекарь замечает карандашные записки на полях книг, которые возвращает один читатель. Ответы появляются даже в книгах, выданных другим людям, и вскоре у загадки собирается целый круг участников. История держится на небольших открытиях, мягком юморе и внимании к тому, как одни и те же строки люди читают по-разному.",
    why: "Лёгкая интрига, живые диалоги и мягкий юмор.",
    profile: {
      tone: 4, heaviness: 2, pace: 5, tension: 4, comfort: 4, depth: 2, complexity: 3,
      ending: "open", warnings: [], themes: ["тайна", "юмор"],
    },
  },
];

function demoBook(book: MockBook): Book {
  const query = encodeURIComponent(`${book.title} ${book.author}`);

  return {
    ...book,
    cover_url: null,
    // Те же площадки, что отдаёт настоящий API (api/app/links.py).
    where: [
      { name: "Литрес", url: `https://www.litres.ru/search/?q=${query}` },
      { name: "НЭБ", url: `https://rusneb.ru/search/?q=${query}` },
    ],
  };
}

type MockSession = {
  viewed: boolean;
  recommendations: number;
  subscribeClicked: boolean;
  whereClicks: number;
};

type MockState = {
  sessions: Record<string, MockSession>;
  feedback: Record<string, Verdict>;
  waitlist: number;
};

const mockStateKey = "read-flags:mock-state";

function isMockState(value: unknown): value is MockState {
  return isRecord(value) && isCount(value.waitlist)
    && isRecord(value.feedback) && Object.values(value.feedback).every((verdict) => verdict === "hit" || verdict === "miss")
    && isRecord(value.sessions) && Object.values(value.sessions).every((session) => (
      isRecord(session) && typeof session.viewed === "boolean" && typeof session.subscribeClicked === "boolean"
      && isCount(session.recommendations) && isCount(session.whereClicks)
    ));
}

function readState(): MockState {
  const saved = localStorage.getItem(mockStateKey);
  if (saved) {
    try {
      const state: unknown = JSON.parse(saved);
      if (isMockState(state)) return state;
    } catch {
      // Повреждённая запись не должна мешать прогону демо.
    }
  }

  return { sessions: {}, feedback: {}, waitlist: 0 };
}

function updateState(update: (state: MockState) => void): void {
  const state = readState();
  update(state);
  localStorage.setItem(mockStateKey, JSON.stringify(state));
}

function getSession(state: MockState, sessionId: string): MockSession {
  return (state.sessions[sessionId] ??= {
    viewed: false,
    recommendations: 0,
    subscribeClicked: false,
    whereClicks: 0,
  });
}

function jsonResponse<T>(data: T, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function percentage(part: number, total: number): number {
  return total === 0 ? 0 : (100 * part) / total;
}

export const mockApi = {
  moods(): Response {
    return jsonResponse(moods);
  },

  event(sessionId: string, type: EventType): Response {
    updateState((state) => {
      const session = getSession(state, sessionId);
      switch (type) {
        case "page_view":
          session.viewed = true;
          break;
        case "subscribe_click":
          session.subscribeClicked = true;
          break;
        case "where_click":
          session.whereClicks += 1;
          break;
      }
    });

    return new Response(null, { status: 204 });
  },

  recommendations(sessionId: string, input: RecommendationInput, request_id: string): Response {
    const rawText = input.text ?? "";
    const text = rawText.trim();
    const mood = moods.find(({ id }) => id === input.mood_id);
    const validInput = input.mood_id != null
      ? Boolean(mood) && input.text == null
      : Boolean(text) && Array.from(rawText).length <= 300;
    if (!validInput) {
      return jsonResponse({ detail: "Выбери настроение или введи от 1 до 300 знаков." }, 422);
    }

    updateState((state) => {
      getSession(state, sessionId).recommendations += 1;
    });

    const [first, second, third] = bookFixtures;
    return jsonResponse<Recommendation>({
      request_id,
      understood_as: mood?.label ?? text,
      fallback: !mood,
      books: [demoBook(first), demoBook(second), demoBook(third)],
    });
  },

  feedback(requestId: string, verdict: Verdict): Response {
    updateState((state) => {
      state.feedback[requestId] = verdict;
    });

    return new Response(null, { status: 204 });
  },

  waitlist(email: string, consent: boolean): Response {
    const emailPattern = /^[^\s@]+@[a-z\d](?:[a-z\d-]*[a-z\d])?(?:\.[a-z\d](?:[a-z\d-]*[a-z\d])?)+$/i;
    if (!consent || !emailPattern.test(email)) {
      return jsonResponse({ detail: "Введи корректную почту и подтверди согласие." }, 422);
    }

    updateState((state) => {
      state.waitlist += 1;
    });

    return new Response(null, { status: 201 });
  },

  stats(): Response {
    const { sessions, feedback, waitlist } = readState();
    const allSessions = Object.values(sessions);
    const verdicts = Object.values(feedback);
    const visitors = allSessions.filter((session) => session.viewed).length;

    return jsonResponse<Stats>({
      visitors,
      recommendations: allSessions.reduce((total, session) => total + session.recommendations, 0),
      visitors_with_recommendation_pct: percentage(
        allSessions.filter((session) => session.recommendations > 0).length,
        visitors,
      ),
      hit_rate_pct: percentage(verdicts.filter((verdict) => verdict === "hit").length, verdicts.length),
      subscribe_click_pct: percentage(allSessions.filter((session) => session.subscribeClicked).length, visitors),
      waitlist,
    });
  },
};
