const element = (id) => document.getElementById(id);
let calendar, review, dates;
const status = (message) => { element("status").textContent = message; };

export async function api(path, body = {}) {
  const response = await fetch("/api/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}

function format(slot, options) {
  return new Intl.DateTimeFormat("en-GB", {timeZone: calendar.timezone, ...options}).format(new Date(slot));
}

function label(slot) {
  return format(slot, {dateStyle: "full", timeStyle: "long"});
}

function option(value, text) {
  return new Option(text, value);
}

function renderSlots() {
  const slots = dates.get(element("day").value) || [];
  element("slot").replaceChildren(...slots.map(slot => option(slot, format(slot, {
    hour: "2-digit", minute: "2-digit", timeZoneName: "shortOffset",
  }))));
  element("review-button").disabled = !slots.length;
}

async function refresh() {
  calendar = await api("calendar");
  element("service").textContent = calendar.service;
  element("details").textContent = calendar.duration + " minutes · " + calendar.timezone;
  const previous = element("day").value;
  dates = new Map();
  for (const slot of calendar.slots) {
    const date = format(slot, {weekday: "long", year: "numeric", month: "long", day: "numeric"});
    if (!dates.has(date)) dates.set(date, []);
    dates.get(date).push(slot);
  }
  element("day").replaceChildren(...Array.from(dates.keys(), date => option(date, date)));
  if (dates.has(previous)) element("day").value = previous;
  renderSlots();

  const items = calendar.bookings.map(booking => {
    const row = document.createElement("li");
    row.textContent = booking.name + " · " + label(booking.slot);
    const cancel = document.createElement("button");
    cancel.textContent = "Cancel booking";
    cancel.setAttribute("aria-label", "Cancel booking on " + label(booking.slot));
    cancel.onclick = () => run(cancel, async () => {
      if (!window.confirm("Cancel the booking on " + label(booking.slot) + "?")) return;
      await api("cancel", {id: booking.id});
      status("Booking cancelled.");
      await refresh();
      element("bookings-heading").focus();
    });
    row.append(cancel);
    return row;
  });
  if (!items.length) {
    const empty = document.createElement("li");
    empty.textContent = "No bookings in this browser session.";
    items.push(empty);
  }
  element("bookings").replaceChildren(...items);
  if (!dates.size) status("No appointments are currently available.");
  element("voice").hidden = !calendar.voice;
}

async function run(button, action) {
  button.disabled = true;
  try {
    await action();
  } catch (error) {
    status(error.message);
  } finally {
    button.disabled = false;
  }
}

export function showReview(value) {
  review = value;
  element("summary").textContent = value.name + " · " + calendar.service + " · " + label(value.slot);
  element("choose").hidden = true;
  element("review").hidden = false;
  element("review-title").focus();
}

function closeReview() {
  review = null;
  element("choose").hidden = false;
  element("review").hidden = true;
  element("day").focus();
}

element("day").onchange = renderSlots;
element("edit").onclick = closeReview;
element("choose").onsubmit = event => {
  event.preventDefault();
  run(event.submitter, async () => {
    showReview(await api("review", {slot: element("slot").value, name: element("name").value}));
  });
};
element("review").onsubmit = event => {
  event.preventDefault();
  run(event.submitter, async () => {
    await api("confirm", {id: review.id});
    closeReview();
    status("Booking confirmed.");
    await refresh();
    element("bookings-heading").focus();
  });
};
element("voice").onclick = async () => {
  const {toggleVoice} = await import("/voice.js");
  await toggleVoice({api, showReview, status, button: element("voice"), audio: element("call-audio")});
};
refresh().catch(error => status(error.message));
