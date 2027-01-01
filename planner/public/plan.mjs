// The arithmetic. The page and the server use this same file, so the saved numbers are never just what a browser claims.
export const DAYS = ["mon", "tue", "wed", "thu", "fri"];

// The n busiest days. When days are equally busy, prefer days that are not back to back and near midweek.
export function bestDays(people, n = 2) {
  let best = null;
  for (let mask = 1; mask < 32; mask++) {
    const days = [0, 1, 2, 3, 4].filter(i => mask & (1 << i));
    if (days.length !== n || days.some(i => !people[i])) continue;
    const total = days.reduce((s, i) => s + people[i], 0);
    const apart = days.every((d, k) => k === 0 || d - days[k - 1] > 1) ? 1 : 0;  // not two days in a row
    const middle = -days.reduce((s, d) => s + Math.abs(d - 2), 0) - Math.abs(days.reduce((s, d) => s + d - 2, 0));  // around Wednesday
    const rank = [total, apart, middle], k = best ? rank.findIndex((v, i) => v !== best.rank[i]) : 0;
    if (!best || (k >= 0 && rank[k] > best.rank[k])) best = {days, rank};
  }
  return best ? best.days : n > 1 ? bestDays(people, n - 1) : [];
}

export function makePlan({people, days, share, subsidy}, page) {
  const lo = Math.max(0, share - page.share.margin), hi = Math.min(100, share + page.share.margin);
  const meals = i => [Math.round(people[i] * lo / 100), Math.round(people[i] * hi / 100)];
  const perDay = days.map(i => ({day: i, people: people[i], meals: meals(i)}));
  const total = [0, 1].map(k => perDay.reduce((s, d) => s + d.meals[k], 0) * page.weeks);
  const present = [0, 1, 2, 3, 4].filter(i => people[i] > 0 && !days.includes(i));
  const quiet = present.sort((a, b) => people[a] - people[b])[0];
  const busiest = Math.max(0, ...days.map(i => people[i]));
  return {
    range: [lo, hi], perDay, total,
    cost: total.map(m => Math.round(m * subsidy * 100) / 100),
    employee: [page.price.min, page.price.max].map(p => Math.round((p - subsidy) * 100) / 100),
    quiet: quiet !== undefined && people[quiet] <= busiest / 2 ? {day: quiet, meals: meals(quiet)} : null,
  };
}
