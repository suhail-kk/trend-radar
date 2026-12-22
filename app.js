/* No generated content is interpreted as HTML or executed. */
const STORAGE_KEY = "daily-dsa.progress.v1";
const THEME_KEY = "daily-dsa.theme.v1";
const PAGE_SIZE = 10;
const $ = id => document.getElementById(id);
let challenges = [], selectedId = null, completions = {}, page = 1;
let storageAvailable = true;

export function localDay(value = new Date()) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return null;
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

export function learningStreak(completedAt, now = new Date()) {
  const days = new Set(Object.values(completedAt).map(localDay).filter(Boolean));
  const cursor = new Date(now);
  cursor.setHours(12, 0, 0, 0); // Civil dates handle DST without assuming 24-hour days.
  if (!days.has(localDay(cursor))) cursor.setDate(cursor.getDate() - 1);
  let count = 0;
  while (days.has(localDay(cursor))) {
    count++;
    cursor.setDate(cursor.getDate() - 1);
  }
  return count;
}

export function progressStats(items, completedAt, now = new Date()) {
  const known = Object.fromEntries(items.filter(item => completedAt[item.id]).map(item => [item.id, completedAt[item.id]]));
  const total = items.length, solved = Object.keys(known).length;
  return {total, solved, remaining: total - solved, percentage: total ? Math.round(solved / total * 100) : 0, streak: learningStreak(known, now)};
}

function readStorage(key, fallback) {
  try {return localStorage.getItem(key) ?? fallback;}
  catch {storageAvailable = false; return fallback;}
}

function saveStorage(key, value) {
  try {localStorage.setItem(key, value);}
  catch {storageAvailable = false;}
  showStorageNotice();
}

function showStorageNotice() {
  $("storage-notice").hidden = storageAvailable;
  $("storage-notice").textContent = "Browser storage is unavailable. Progress and theme changes will last for this tab only.";
}

function readCompletions() {
  try {
    const parsed = JSON.parse(readStorage(STORAGE_KEY, "{}"));
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    return Object.fromEntries(Object.entries(parsed).filter(([id, value]) => /^dsa-\d{4,}$/.test(id) && typeof value === "string" && Number.isFinite(Date.parse(value)) && Date.parse(value) <= Date.now()));
  } catch {return {};}
}

function setTheme(theme, persist = false) {
  document.documentElement.dataset.theme = theme;
  const next = theme === "dark" ? "light" : "dark";
  $("theme-toggle").textContent = `${next[0].toUpperCase() + next.slice(1)} theme`;
  $("theme-toggle").setAttribute("aria-label", `Switch to ${next} theme`);
  document.querySelector('meta[name="theme-color"]').content = theme === "dark" ? "#14181f" : "#f8f9fb";
  if (persist) saveStorage(THEME_KEY, theme);
}

function node(tag, content, className) {
  const element = document.createElement(tag);
  if (content !== undefined) element.textContent = String(content);
  if (className) element.className = className;
  return element;
}

function setList(id, items, tag = "li") {
  $(id).replaceChildren(...items.map(item => node(tag, item)));
}

function prettyJSON(value) {return JSON.stringify(value, null, 2);}
function dateLabel(value) {return new Date(`${value}T12:00:00Z`).toLocaleDateString(undefined, {year: "numeric", month: "short", day: "numeric", timeZone: "UTC"});}

function exampleNodes(examples, includeExplanation) {
  return examples.map((example, index) => {
    const box = node("div", undefined, "example");
    box.append(node("h4", `${includeExplanation ? "Example" : "Test"} ${index + 1}`));
    const pre = node("pre");
    pre.append(node("code", `Input\n${prettyJSON(example.input)}\n\nExpected output\n${prettyJSON(example.expected_output)}`));
    box.append(pre);
    if (includeExplanation) box.append(node("p", example.explanation));
    return box;
  });
}

function updateProgress() {
  const stats = progressStats(challenges, completions);
  for (const key of ["total", "solved", "remaining", "streak"]) $(key).textContent = stats[key];
  $("percentage").textContent = `${stats.percentage}%`;
  $("progress").value = stats.percentage;
  $("progress").textContent = `${stats.percentage}%`;
}

function renderChallenge(id, focus = false) {
  const item = challenges.find(challenge => challenge.id === id);
  if (!item) return;
  selectedId = id;
  $("challenge").hidden = false;
  const latest = item.id === challenges.at(-1).id;
  const todayIST = new Intl.DateTimeFormat("en-CA", {timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit"}).format(new Date());
  $("latest-label").textContent = latest ? item.date === todayIST ? "Today's challenge" : "Latest available challenge" : "From the archive";
  $("back-latest").hidden = latest;
  $("challenge-number").textContent = `NO. ${String(item.challenge_number).padStart(3, "0")}`;
  $("challenge-date").textContent = dateLabel(item.date);
  $("difficulty").textContent = item.difficulty;
  $("difficulty").className = `difficulty ${item.difficulty.toLowerCase()}`;
  $("topic").textContent = item.topic;
  $("challenge-title").textContent = item.title;
  $("tags").replaceChildren(...item.tags.map(tag => node("span", tag, "tag")));
  for (const [id, key] of [["problem-statement", "problem_statement"], ["input-format", "input_format"], ["output-format", "output_format"], ["starter-code", "starter_code"]]) $(id).textContent = item[key];
  setList("constraints", item.constraints);
  $("examples").replaceChildren(...exampleNodes(item.examples, true));
  $("hints").replaceChildren(...item.hints.map((hint, index) => {
    const details = node("details");
    details.append(node("summary", `Hint ${index + 1}`), node("p", hint));
    return details;
  }));
  $("solution").hidden = true;
  $("solution").querySelectorAll("pre").forEach(pre => {pre.scrollLeft = 0;});
  $("show-solution").textContent = "Show solution";
  $("show-solution").setAttribute("aria-expanded", "false");
  $("solution-approach").textContent = item.solution.approach;
  $("solution-explanation").textContent = item.solution.explanation;
  setList("solution-steps", item.solution.steps);
  $("solution-code").textContent = item.solution.code;
  for (const [id, key] of [["time-complexity", "time_complexity"], ["time-explanation", "time_complexity_explanation"], ["space-complexity", "space_complexity"], ["space-explanation", "space_complexity_explanation"]]) $(id).textContent = item.solution[key];
  $("verification").textContent = "AI-generated solution · Syntax and structure checked. Not execution-verified; examples, correctness and complexity still need review.";
  $("test-cases").replaceChildren(...exampleNodes(item.test_cases, false));
  updateSolvedButton();
  const position = challenges.indexOf(item);
  $("previous-challenge").disabled = position === 0;
  $("next-challenge").disabled = position === challenges.length - 1;
  $("copy-status").textContent = "";
  history.replaceState(null, "", `#challenge=${encodeURIComponent(id)}`);
  renderArchive();
  if (focus) {$("challenge").focus({preventScroll: true}); $("challenge").scrollIntoView({block: "start"});}
}

function updateSolvedButton() {
  const completedAt = completions[selectedId];
  $("mark-solved").textContent = completedAt ? "✓ Solved · Mark unsolved" : "Mark as solved";
  $("mark-solved").setAttribute("aria-pressed", String(Boolean(completedAt)));
  $("solved-date").textContent = completedAt ? `Completed ${new Date(completedAt).toLocaleDateString()}` : "";
}

export function filterArchive(items, completedAt, filters) {
  const needle = filters.search.trim().toLocaleLowerCase();
  const result = items.filter(item => (!needle || item.title.toLocaleLowerCase().includes(needle))
    && (!filters.difficulty || item.difficulty === filters.difficulty)
    && (!filters.topic || item.topic === filters.topic)
    && (!filters.status || Boolean(completedAt[item.id]) === (filters.status === "solved")));
  return result.sort((a, b) => filters.sort === "oldest" ? a.challenge_number - b.challenge_number : b.challenge_number - a.challenge_number);
}

function renderArchive() {
  const filtered = filterArchive(challenges, completions, {search: $("search").value, difficulty: $("filter-difficulty").value, topic: $("filter-topic").value, status: $("filter-status").value, sort: $("sort").value});
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  page = Math.max(1, Math.min(page, pages));
  $("archive-count").textContent = `${filtered.length} challenge${filtered.length === 1 ? "" : "s"}`;
  $("archive-list").replaceChildren();
  if (!filtered.length) $("archive-list").append(node("p", challenges.length ? "No challenges match these filters." : "Your practice library will appear here after the first generation.", "state"));
  for (const item of filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)) {
    const button = node("button", undefined, "archive-row");
    button.type = "button";
    button.setAttribute("aria-current", String(item.id === selectedId));
    const solved = Boolean(completions[item.id]);
    button.setAttribute("aria-label", `Challenge ${item.challenge_number}: ${item.title}, ${item.difficulty}, ${item.topic}, ${dateLabel(item.date)}, ${solved ? "solved" : "unsolved"}`);
    button.append(node("span", `#${String(item.challenge_number).padStart(3, "0")}`, "mono"), node("span", item.title, "archive-title"), node("span", item.difficulty, `difficulty ${item.difficulty.toLowerCase()}`), node("span", item.topic, "row-topic"), node("span", dateLabel(item.date), "row-date"), node("span", solved ? "✓ Solved" : "Unsolved", `row-status ${solved ? "status-solved" : ""}`));
    button.addEventListener("click", () => renderChallenge(item.id, true));
    $("archive-list").append(button);
  }
  $("page-label").textContent = `Page ${page} of ${pages}`;
  $("page-previous").disabled = page === 1;
  $("page-next").disabled = page === pages;
}

async function copyCode(id) {
  try {
    await navigator.clipboard.writeText($(id).textContent);
    $("copy-status").textContent = "Code copied to clipboard.";
  } catch {
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents($(id));
    selection.removeAllRanges(); selection.addRange(range);
    $("copy-status").textContent = "Clipboard unavailable. Code selected; press Ctrl+C or Command+C to copy.";
  }
}

function validateData(items) {
  if (!Array.isArray(items)) throw new Error("Expected an array");
  const ids = new Set(), dates = new Set();
  for (const item of items) {
    if (!item || typeof item !== "object" || !/^dsa-\d{4,}$/.test(item.id) || !Number.isInteger(item.challenge_number) || item.challenge_number < 1 || item.id !== `dsa-${String(item.challenge_number).padStart(4, "0")}` || ids.has(item.id) || !/^\d{4}-\d{2}-\d{2}$/.test(item.date) || !Number.isFinite(Date.parse(item.date)) || dates.has(item.date)) throw new Error("Invalid record");
    ids.add(item.id); dates.add(item.date);
    if (!["Easy", "Medium", "Hard"].includes(item.difficulty)) throw new Error("Invalid difficulty");
    for (const key of ["title", "slug", "topic", "problem_statement", "input_format", "output_format", "starter_code"]) if (typeof item[key] !== "string" || !item[key].trim()) throw new Error("Missing text");
    for (const key of ["tags", "constraints", "hints"]) if (!Array.isArray(item[key]) || !item[key].length || item[key].some(value => typeof value !== "string")) throw new Error("Invalid list");
    if (!item.solution || !Array.isArray(item.solution.steps) || item.solution.steps.some(value => typeof value !== "string")) throw new Error("Missing solution");
    for (const key of ["code", "approach", "explanation", "time_complexity", "time_complexity_explanation", "space_complexity", "space_complexity_explanation"]) if (typeof item.solution[key] !== "string") throw new Error("Invalid solution");
    for (const key of ["examples", "test_cases"]) {
      if (!Array.isArray(item[key]) || item[key].length < (key === "examples" ? 2 : 5)) throw new Error("Invalid examples");
      for (const example of item[key]) if (!example || typeof example.input !== "object" || example.input === null || Array.isArray(example.input) || !Object.hasOwn(example, "expected_output") || key === "examples" && typeof example.explanation !== "string") throw new Error("Invalid example");
    }
  }
  const sorted = [...items].sort((a, b) => a.challenge_number - b.challenge_number);
  if (sorted.some((item, index) => item.challenge_number !== index + 1 || index && item.date <= sorted[index - 1].date)) throw new Error("Invalid archive order");
  return sorted;
}

async function loadChallenges() {
  $("retry").hidden = true;
  $("challenge").hidden = true;
  $("load-state").hidden = false;
  $("load-state").textContent = "Loading your daily practice…";
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch("data/challenges.json", {cache: "no-store", signal: controller.signal});
    if (!response.ok) throw new Error("Fetch failed");
    challenges = validateData(await response.json());
    $("load-state").hidden = challenges.length > 0;
    if (!challenges.length) $("load-state").textContent = "A fresh start. No challenges yet — run the generator or wait for the daily workflow.";
    const topics = [...new Set(challenges.map(item => item.topic))].sort();
    $("filter-topic").replaceChildren(new Option("All topics", ""), ...topics.map(topic => new Option(topic, topic)));
    updateProgress();
    renderArchive();
    if (challenges.length) {
      const hashId = location.hash.startsWith("#challenge=") ? location.hash.slice(11) : null;
      renderChallenge(challenges.some(item => item.id === hashId) ? hashId : challenges.at(-1).id);
    }
  } catch {
    challenges = []; selectedId = null;
    updateProgress(); renderArchive();
    $("load-state").textContent = "Couldn't load the challenge archive. Serve this folder over HTTP, check data/challenges.json, then try again.";
    $("retry").hidden = false;
  } finally {clearTimeout(timeout);}
}

function init() {
  completions = readCompletions();
  const savedTheme = readStorage(THEME_KEY, "");
  setTheme(["dark", "light"].includes(savedTheme) ? savedTheme : matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  showStorageNotice();
  $("theme-toggle").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark", true));
  $("footer-year").textContent = new Date().getFullYear();
  // A GitHub Pages URL reveals its repository without shipping credentials/config.
  if (location.hostname.endsWith(".github.io")) {
    const owner = location.hostname.split(".")[0], repository = location.pathname.split("/").filter(Boolean)[0] || `${owner}.github.io`;
    $("repo-link").href = `https://github.com/${encodeURIComponent(owner)}/${encodeURIComponent(repository)}`;
  }
  $("show-solution").addEventListener("click", () => {
    const show = $("solution").hidden;
    $("solution").hidden = !show;
    $("show-solution").textContent = show ? "Hide solution" : "Show solution";
    $("show-solution").setAttribute("aria-expanded", String(show));
  });
  $("mark-solved").addEventListener("click", () => {
    if (!selectedId) return;
    if (completions[selectedId]) delete completions[selectedId];
    else completions[selectedId] = new Date().toISOString();
    saveStorage(STORAGE_KEY, JSON.stringify(completions));
    updateProgress(); updateSolvedButton(); renderArchive();
  });
  $("copy-starter").addEventListener("click", () => copyCode("starter-code"));
  $("copy-solution").addEventListener("click", () => copyCode("solution-code"));
  for (const id of ["search", "filter-difficulty", "filter-topic", "filter-status", "sort"]) $(id).addEventListener(id === "search" ? "input" : "change", () => {page = 1; renderArchive();});
  $("page-previous").addEventListener("click", () => {page--; renderArchive();});
  $("page-next").addEventListener("click", () => {page++; renderArchive();});
  for (const [id, offset] of [["previous-challenge", -1], ["next-challenge", 1]]) $(id).addEventListener("click", () => {
    const index = challenges.findIndex(item => item.id === selectedId);
    const next = challenges[index + offset];
    if (next) renderChallenge(next.id, true);
  });
  $("back-latest").addEventListener("click", event => {event.preventDefault(); renderChallenge(challenges.at(-1).id, true);});
  $("retry").addEventListener("click", loadChallenges);
  window.addEventListener("storage", event => {
    if (event.key === STORAGE_KEY || event.key === null) {
      completions = readCompletions(); updateProgress();
      if (selectedId) updateSolvedButton();
      renderArchive();
    }
    if (event.key === THEME_KEY || event.key === null) {
      const theme = readStorage(THEME_KEY, "light");
      setTheme(theme === "dark" ? "dark" : "light");
    }
  });
  loadChallenges();
}

if (document.getElementById("challenge")) init();
