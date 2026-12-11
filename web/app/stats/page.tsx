"use client";

import { useEffect, useState } from "react";
import { getStats, type Stats } from "../../lib/api";

const totals = [
  ["visitors", "Посетители"],
  ["recommendations", "Подборки"],
  ["waitlist", "Почты в листе ожидания"],
] as const;

const goals = [
  ["hit_rate_pct", "Попали в настроение", 70],
  ["visitors_with_recommendation_pct", "Дошли до подборки", 45],
  ["subscribe_click_pct", "Нажали на подписку", 5],
] as const;

const numberFormat = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });

export default function StatsPage() {
  const [stats, setStats] = useState<Stats>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let isRefreshing = false;

    async function refresh() {
      if (isRefreshing) return;
      isRefreshing = true;
      try {
        const latest = await getStats();
        if (active) {
          setStats(latest);
          setFailed(false);
        }
      } catch {
        if (active) setFailed(true);
      } finally {
        isRefreshing = false;
      }
    }

    // В Strict Mode пробный запуск эффекта очищается до первого запроса.
    const initialRefresh = window.setTimeout(refresh, 0);
    const refreshTimer = window.setInterval(refresh, 10_000);
    return () => {
      active = false;
      window.clearTimeout(initialRefresh);
      window.clearInterval(refreshTimer);
    };
  }, []);

  return (
    <section className="mx-auto max-w-3xl" aria-labelledby="stats-title">
      <h1 id="stats-title" className="mb-6 text-3xl font-extrabold tracking-tight sm:text-5xl">Статистика</h1>
      {failed && (
        <p role="alert" className="mb-4">
          {stats
            ? "Не получилось обновить статистику. Пока показываем последние полученные данные."
            : "Не получилось загрузить статистику. Попробуем ещё раз."}
        </p>
      )}
      {!stats && !failed && <p role="status">Загружаем статистику…</p>}
      {stats && (
        <>
          <dl className="grid gap-3 sm:grid-cols-3">
            {totals.map(([key, label]) => (
              <div key={key} className="panel p-5">
                <dt className="text-sm font-bold text-(--muted)">{label}</dt>
                <dd className="mt-1 text-4xl font-extrabold tabular-nums">{numberFormat.format(stats[key])}</dd>
              </div>
            ))}
          </dl>
          <dl className="mt-4 grid gap-3 sm:grid-cols-3">
            {goals.map(([key, label, target], index) => {
              const achieved = stats[key] >= target;
              const value = numberFormat.format(stats[key]);
              const roundedToGoal = !achieved && value === numberFormat.format(target);
              return (
                <div key={key} className={achieved ? "panel bg-green-100 p-5 text-green-950" : "panel bg-gray-100 p-5"}>
                  <dt className="text-sm font-bold">KR {index + 1} · {label}</dt>
                  <dd className="mt-1 text-3xl font-extrabold tabular-nums">{roundedToGoal ? `<${value}%` : `${value}%`}</dd>
                  <dd className="mt-1 text-sm">Цель {target}% · {achieved ? "достигнута" : "пока не достигнута"}</dd>
                </div>
              );
            })}
          </dl>
        </>
      )}
    </section>
  );
}
