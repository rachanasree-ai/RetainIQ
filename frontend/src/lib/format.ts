const LOCALE = "en-US";

const money = new Intl.NumberFormat(LOCALE, { style: "currency", currency: "USD" });
const wholeMoney = new Intl.NumberFormat(LOCALE, {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});
const number = new Intl.NumberFormat(LOCALE);
const percent = new Intl.NumberFormat(LOCALE, { style: "percent", maximumFractionDigits: 0 });
const precisePercent = new Intl.NumberFormat(LOCALE, {
  style: "percent",
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const dateTime = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" });
const shortDate = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });

const day = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" });

/* The API sends money as text, because a number could lose a cent on the way. */
export const formatMoney = (value: string | number) => money.format(Number(value));
export const formatWholeMoney = (value: string | number) => wholeMoney.format(Number(value));
export const formatNumber = (value: number) => number.format(value);
export const formatPercent = (value: number) => percent.format(value);
export const formatPrecisePercent = (value: number) => precisePercent.format(value);
export const formatDateTime = (value: string) => dateTime.format(new Date(value));
export const formatDate = (value: string) => shortDate.format(new Date(value));
/** For dates without a time, such as "2026-03-01". They must not move with the time zone. */
export const formatDay = (value: string) => day.format(new Date(value));
/** Today in the form that date fields use. */
export const today = () => new Date().toLocaleDateString("en-CA");
