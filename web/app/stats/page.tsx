"use client";

import { useEffect, useState, type CSSProperties } from "react";
import { getStats, type Stats } from "../../lib/api";

const totals = [
  ["visitors", "посетителей"],
  ["recommendations", "подборок"],
  ["waitlist", "почт в листе ожидания"],
] as const;

const goals = [
  ["hit_rate_pct", "Попали в настроение", 70],
  ["visitors_with_recommendation_pct", "Дошли до подборки", 45],
  ["subscribe_click_pct", "Нажали на подписку", 5],
] as const;

const numberFormat = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });

/** Шкала до двойной цели (но не больше 100 %): цель 5 % иначе не видна с последнего ряда. */
function scaleFor(target: number): number {
  return Math.min(100, target * 2);
}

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
    <section className="stats" aria-labelledby="stats-title">
      <header className="stats-head">
        <h1 id="stats-title">Статистика</h1>
        <p className="muted">Обновляется каждые 10 секунд</p>
      </header>
      {failed && (
        <p role="alert" className="notice">
          {stats
            ? "Не получилось обновить статистику. Пока показываем последние полученные данные."
            : "Не получилось загрузить статистику. Попробуем ещё раз через 10 секунд."}
        </p>
      )}
      {!stats && !failed && <p role="status">Загружаем статистику…</p>}
      {stats && (
        <>
          <dl className="totals">
            {totals.map(([key, label]) => (
              <div key={key}>
                <dt>{label}</dt>
                <dd>{numberFormat.format(stats[key])}</dd>
              </div>
            ))}
          </dl>

          <h2 className="sr-only">Цели KR</h2>
          <dl className="goals">
            {goals.map(([key, label, target], index) => {
              const value = stats[key];
              const achieved = value >= target;
              const shown = numberFormat.format(value);
              const roundedToGoal = !achieved && shown === numberFormat.format(target);
              const scale = scaleFor(target);
              const fill = Math.min(value, scale) / scale;
              const rawGap = Math.max(0, target - value);
              const gap = numberFormat.format(rawGap) === "0" ? "меньше 0,1" : numberFormat.format(rawGap);
              return (
                <div key={key} className={achieved ? "goal done" : "goal"}>
                  <dt>
                    <span className="goal-kr">KR {index + 1}.</span> {label}
                  </dt>
                  <dd className="goal-value">{roundedToGoal ? `<${shown}` : shown}<span>%</span></dd>
                  <dd className="goal-bar" style={{ "--fill": fill, "--goal": target / scale } as CSSProperties}>
                    <span className="goal-track" aria-hidden="true">
                      <span className="goal-fill" />
                      <span className={target / scale > 0.6 ? "goal-flag flip" : "goal-flag"}><span>цель {target} %</span></span>
                    </span>
                    <span className="goal-scale" aria-hidden="true"><span>0</span><span>{scale} %</span></span>
                  </dd>
                  <dd className="goal-status">
                    {achieved ? `Цель ${target} % достигнута` : `До цели ${target} % не хватает ${gap} п. п.`}
                  </dd>
                </div>
              );
            })}
          </dl>
        </>
      )}
    </section>
  );
}
