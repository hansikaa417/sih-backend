export function last7Days() {
  const end = new Date();
  const start = new Date(end);
  start.setDate(end.getDate() - 7);
  return format(start, end);
}

export function last3Days() {
  const end = new Date();
  const start = new Date(end);
  start.setDate(end.getDate() - 3);
  return format(start, end);
}

export function last1Day() {
  const end = new Date();
  const start = new Date(end);
  start.setDate(end.getDate() - 1);
  return format(start, end);
}

function format(s, e) {
  const f = d => d.toISOString().split("T")[0];
  return { startdate: f(s), enddate: f(e) };
}
