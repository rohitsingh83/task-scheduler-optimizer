import type { Scenario, Task } from "./api";

const HINDI = ["रवि", "सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"];
const LONG = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTH = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export type Day = { index: number; number: string; hindi: string; name: string; short: string; month: string; sunday: boolean };

export function dayOf(s: Scenario, index: number): Day {
  const start = s.start_date ? new Date(`${s.start_date}T00:00:00`) : null;
  if (!start || isNaN(+start))
    return { index, number: String(index + 1), hindi: "दिन", name: `Day ${index + 1}`, short: `Day ${index + 1}`, month: "", sunday: false };
  const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + index);
  return {
    index, number: String(d.getDate()), hindi: HINDI[d.getDay()], name: LONG[d.getDay()], short: LONG[d.getDay()].slice(0, 3),
    month: `${MONTH[d.getMonth()]} ${d.getFullYear()}`, sunday: d.getDay() === 0,
  };
}

export const clock = (h: number) => {
  const minutes = Math.round((((h % 24) + 24) % 24) * 60);
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
};
/** The end of a task at midnight belongs to the day before. */
export const until = (h: number) => (h % 24 === 0 ? "24:00" : clock(h));
export const dayIndex = (h: number, end = false) => Math.floor((h - (end ? 1e-6 : 0)) / 24);
export const moment = (s: Scenario, h: number, end = false) => `${dayOf(s, dayIndex(h, end)).short} ${end ? until(h) : clock(h)}`;
export const span = (s: Scenario, a: number, b: number) =>
  dayIndex(a) === dayIndex(b, true) ? `${dayOf(s, dayIndex(a)).short}, ${clock(a)} to ${until(b)}` : `${moment(s, a)} to ${moment(s, b, true)}`;
export const hours = (h: number) => `${+h.toFixed(2)} ${h === 1 ? "hour" : "hours"}`;
export const rupees = (x: number) => `₹${Math.round(x).toLocaleString("en-IN")}`;
export const label = (t: Task | undefined) => (t ? t.name || t.task_id : "");
