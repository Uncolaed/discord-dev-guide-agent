// Renders the built bundle in jsdom: proves the page mounts, not just that it returns 200.
import { JSDOM } from "jsdom";
import { pathToFileURL } from "node:url";

const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', {
  url: "http://127.0.0.1:8000/",
  pretendToBeVisual: true,
});

const g = globalThis;
for (const key of ["window", "document", "HTMLElement", "Element", "Node", "getComputedStyle", "requestAnimationFrame", "cancelAnimationFrame", "MutationObserver"]) {
  try { Object.defineProperty(g, key, { value: dom.window[key], configurable: true, writable: true }); } catch {}
}
try { Object.defineProperty(g, "navigator", { value: dom.window.navigator, configurable: true }); } catch {}
dom.window.Element.prototype.scrollIntoView = () => {};
const mm = () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
g.matchMedia = mm; dom.window.matchMedia = mm;
g.fetch = async () => ({
  ok: true,
  status: 200,
  json: async () => ({ status: "ok", indexed_chunks: 303, provider: "gemini", model: "gemini-3.5-flash-lite", error: null }),
});

await import(pathToFileURL(process.cwd() + "/" + process.argv[2]).href);
await new Promise((resolve) => setTimeout(resolve, 400));

const text = dom.window.document.body.textContent.replace(/\s+/g, " ").trim();
console.log("RENDERED:", text.slice(0, 200));
console.log("HAS_TITLE:", text.includes("Discord docs agent"));
console.log("HAS_CHUNKS:", text.includes("303 chunks"));
console.log("HAS_SUGGESTION:", text.includes("Content Security Policy"));
