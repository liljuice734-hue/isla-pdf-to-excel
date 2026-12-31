const $ = (id) => document.getElementById(id);
const NAMES = { supplier: "Supplier", tpin: "Supplier TPIN", number: "Invoice number", date: "Invoice date", due: "Due date", currency: "Currency", subtotal: "Subtotal", discount: "Discount", tax: "Tax", total: "Total" };
const MONEY = ["subtotal", "discount", "tax", "total"];
let batch = null, now = 0, timer, asked = 0;

const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
const open = (i) => Object.keys(i.problems).filter((k) => !i.confirmed.includes(k));
const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;

async function ask(url, body) {
  let answer;
  try { answer = await fetch(url, body && (body instanceof FormData ? { method: "POST", body } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })); }
  catch { throw new Error("The app is not answering. Start it again, then reload this page."); }
  if (!answer.ok) { const d = (await answer.json().catch(() => ({}))).detail; throw new Error(typeof d === "string" ? d : "One of the values cannot be used. Check for very long text."); }
  return answer;
}
const say = (text, wrong = false) => { $("start-status").textContent = text; $("start-status").className = wrong ? "wrong" : ""; };

async function begin(work) {
  say("Reading the invoices…"); $("samples").disabled = $("files").disabled = true;
  try {
    batch = await (await work()).json(); now = 0; say("");
    $("start").hidden = true; $("work").hidden = false; draw(); $("paper").focus();
  } catch (e) { say(e.message, true); }
  $("samples").disabled = $("files").disabled = false; $("files").value = "";
}
const send = (files) => { if (files.length) begin(() => { const f = new FormData(); for (const x of files) f.append("files", x); return ask("api/read", f); }); };
$("files").onchange = () => send([...$("files").files]);
$("samples").onclick = () => begin(() => ask("api/samples"));
$("again").onclick = () => { if (confirm("Leave these invoices? Changes that are not in an Excel file will be lost.")) { batch = null; $("work").hidden = true; $("start").hidden = false; } };
for (const name of ["dragover", "dragleave", "drop"]) document.addEventListener(name, (e) => { e.preventDefault(); $("drop").classList.toggle("over", name === "dragover"); if (name === "drop" && !$("start").hidden) send([...e.dataTransfer.files]); });

const tidy = () => ({ invoices: batch.invoices.map(({ file, fields, lines, doubts, confirmed, changed }) => ({ file, changed, fields, lines: lines.map(({ description, quantity, price, total }) => ({ description, quantity, price, total })), doubts, confirmed })), not_read: batch.not_read });

function changed(invoice, place) {
  // A value typed by a person is no longer in doubt, but it is still checked against the others.
  if (place) { if (!invoice.changed.includes(place)) invoice.changed.push(place); delete invoice.doubts[place]; invoice.confirmed = invoice.confirmed.filter((k) => k !== place); }
  clearTimeout(timer);
  timer = setTimeout(async () => {
    const mine = ++asked;
    try {
      const problems = await (await ask("api/check", tidy())).json();
      if (mine !== asked || !batch) return;
      batch.invoices.forEach((x, i) => { x.confirmed = x.confirmed.filter((k) => problems[i][k] === x.problems[k]); x.problems = problems[i]; });
      list(); if (batch.invoices[now] === invoice) marks(invoice);
    } catch (e) { $("left").textContent = e.message; }
  }, 350);
}
const confirmIt = (invoice, place) => { invoice.confirmed.push(place); list(); marks(invoice); const next = $("form").querySelector(".ask button"); (next ?? $("excel")).focus(); };

function list() {
  $("list").replaceChildren(...[...batch.invoices.map((i) => [i, open(i).length]), ...batch.not_read.map((i) => [i, -1])].map(([i, n], at) => {
    const b = make("button", { type: "button", onclick: () => { now = at; draw(); } }, i.file, make("b", { textContent: n < 0 ? "Not read" : n ? `${n} to check` : "Ready" }));
    if (at === now) b.setAttribute("aria-current", "true");
    return make("li", { className: n < 0 ? "no" : n ? "todo" : "done" }, b);
  }));
  const left = batch.invoices.reduce((n, i) => n + open(i).length, 0);
  $("excel").disabled = left > 0 || !batch.invoices.length;
  $("left").textContent = !batch.invoices.length ? "None of these files could be read." : left ? `Check ${plural(left, "value")} before you download.` : "Everything is checked.";
}

function spot(place, scroll = false) {
  const i = batch.invoices[now]; for (const s of $("paper").querySelectorAll(".spot")) s.remove();
  const show = (at, calm) => {
    if (!at?.box) return; const page = i.pages[at.page], [x0, y0, x1, y1] = at.box, s = make("span", { className: calm ? "spot calm" : "spot" });
    Object.assign(s.style, { left: `${x0 / page.width * 100}%`, top: `${y0 / page.height * 100}%`, width: `${(x1 - x0) / page.width * 100}%`, height: `${(y1 - y0) / page.height * 100}%` });
    $("paper").querySelectorAll(".sheet")[at.page].append(s); if (scroll) { const r = s.getBoundingClientRect(), p = $("paper").getBoundingClientRect(); if (r.top < p.top + 30 || r.bottom > p.bottom - 30) $("paper").scrollTop += r.top - p.top - p.height / 3; }
  };
  const where = (k) => k.startsWith("line-") ? i.lines[k.slice(5)] : i.places[k];
  for (const k of open(i)) if (k !== place) show(where(k), false);
  if (place) show(where(place), !open(i).includes(place));
}

function marks(invoice) {
  for (const box of $("form").querySelectorAll("[data-place]")) {
    const place = box.dataset.place, problem = invoice.problems[place], sure = invoice.confirmed.includes(place);
    box.classList.toggle("ask", !!problem && !sure); box.classList.toggle("sure", !!problem && sure);
    const old = box.querySelector(".about"); const inside = [];
    if (problem && !sure) {
      inside.push(make("p", { textContent: problem + "." }));
      const empty = ["supplier", "number", "date", "total"].includes(place) && !invoice.fields[place];
      if (!empty) inside.push(make("button", { type: "button", textContent: place === "repeat" ? "Keep it anyway" : place === "lines" ? "Continue without lines" : "This is right", onclick: () => confirmIt(invoice, place) }));
    } else if (problem) inside.push(make("p", { textContent: "Confirmed by you" }));
    old.replaceChildren(...inside); old.className = "about" + (problem && !sure ? "" : " calm");
    box.hidden = ["repeat", "lines"].includes(place) && !problem;
  }
  spot();
}

function draw() {
  list();
  const missed = batch.not_read[now - batch.invoices.length];
  if (missed) { $("paper").replaceChildren(make("div", { className: "why" }, make("h2", { textContent: missed.file }), make("p", { textContent: missed.why }), make("p", { textContent: "It will be listed on its own sheet in the Excel file." }))); $("form").replaceChildren(); return; }
  const i = batch.invoices[now];
  $("paper").replaceChildren(...i.pages.map((p, n) => make("div", { className: "sheet" }, make("img", { src: p.image, alt: `Page ${n + 1} of ${i.file}` })))); $("paper").scrollTop = 0;
  const about = () => make("div", { className: "about" });
  const box = (k) => {
    const input = make("input", { id: "f-" + k, value: i.fields[k], type: ["date", "due"].includes(k) ? "date" : "text", maxLength: 300, oninput: (e) => { i.fields[k] = e.target.value; changed(i, k); }, onfocus: () => spot(k, true) });
    if (MONEY.includes(k)) input.inputMode = "decimal";
    const d = make("div", { className: "box" + (MONEY.includes(k) ? " n" : "") }, make("label", { htmlFor: "f-" + k, textContent: NAMES[k] }), input, about()); d.dataset.place = k;
    if (input.type === "date") { // the box follows the computer's own format, so the date is also written in words
      const words = make("p", { className: "words", id: "w-" + k }), write = () => { words.textContent = input.value ? new Date(input.value + "T12:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }) : ""; };
      input.setAttribute("aria-describedby", words.id); input.addEventListener("input", write); write(); input.after(words);
    }
    return d;
  };
  const alone = (k) => { const d = make("div", { className: "box" }, about()); d.dataset.place = k; return d; };
  const lines = i.lines.map((l, n) => {
    const part = (k, label, cls = "n") => make("div", {}, make("label", { htmlFor: `l-${n}-${k}`, textContent: label }), make("input", { id: `l-${n}-${k}`, className: cls, value: l[k], maxLength: k === "description" ? 2000 : 300, oninput: (e) => { l[k] = e.target.value; changed(i, `line-${n}`); }, onfocus: () => spot(`line-${n}`, true) }));
    const d = make("div", { className: "line" }, part("description", `Line ${n + 1}`, ""), make("div", { className: "numbers" }, part("quantity", "Quantity"), part("price", "Unit price"), part("total", "Total"), make("button", { type: "button", className: "link", textContent: "Remove", ariaLabel: `Remove line ${n + 1}`, onclick: () => { i.lines.splice(n, 1); i.confirmed = i.confirmed.filter((k) => !k.startsWith("line-")); i.changed = i.changed.filter((k) => !k.startsWith("line-")); changed(i); draw(); } })), about());
    d.dataset.place = `line-${n}`; return d;
  });
  const add = make("button", { type: "button", className: "quiet", textContent: "Add a line", onclick: () => { i.lines.push({ description: "", quantity: "", price: "", total: "" }); changed(i); draw(); $(`l-${i.lines.length - 1}-description`).focus(); } });
  const pair = (...x) => make("div", { className: "pair" }, ...x);
  $("form").replaceChildren(alone("repeat"), box("supplier"), pair(box("number"), box("tpin")), pair(box("date"), box("due")), pair(box("currency"), box("subtotal")), pair(box("discount"), box("tax")), box("total"), make("h2", { textContent: "Lines" }), alone("lines"), ...lines, add);
  $("form").scrollTop = 0; marks(i);
}
$("form").onsubmit = (e) => e.preventDefault();

$("excel").onclick = async () => {
  $("excel").disabled = true;
  try {
    const url = URL.createObjectURL(await (await ask("api/excel", tidy())).blob()); make("a", { href: url, download: "invoices.xlsx" }).click(); setTimeout(() => URL.revokeObjectURL(url), 5000); list(); $("left").textContent = "Downloaded as invoices.xlsx.";
  } catch (e) { list(); $("left").textContent = e.message; }
};
