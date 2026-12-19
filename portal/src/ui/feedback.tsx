import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";

/* Feedback primitives shared by every page: tooltips, the toast, copy buttons,
   scroll reveal, number tweens. One implementation each, so every surface
   answers the pointer the same way. */

export const clamp = (value: number, low: number, high: number) => Math.max(low, Math.min(high, value));

export const escapeHtml = (text: string) =>
  String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c] as string);

/** Tooltip content for `data-tip`: a bold title, optional prose, optional label/value rows. */
export function tip(title: string, rows: [string, string][] = [], prose?: string): string {
  return (
    `<b>${escapeHtml(title)}</b>` +
    (prose ? `<br>${escapeHtml(prose)}` : "") +
    rows.map(([label, value]) => `<div class="row"><span>${escapeHtml(label)}</span><span>${escapeHtml(value)}</span></div>`).join("")
  );
}

let tipElement: HTMLDivElement | null = null;
let toastElement: HTMLDivElement | null = null;
let toastTimer = 0;

/** Install the single tooltip. Any element with `data-tip="<html>"` gets one. */
export function installFeedback(): void {
  if (tipElement) return;
  tipElement = document.createElement("div");
  tipElement.className = "tip";
  tipElement.setAttribute("role", "tooltip");
  document.body.append(tipElement);
  let owner: Element | null = null;
  document.addEventListener("pointermove", (event) => {
    const target = (event.target as Element | null)?.closest?.("[data-tip]") ?? null;
    if (!target || !tipElement) {
      tipElement?.classList.remove("is-on");
      owner = null;
      return;
    }
    if (owner !== target) {
      tipElement.innerHTML = (target as HTMLElement).dataset.tip ?? "";
      owner = target;
    }
    tipElement.classList.add("is-on");
    const box = tipElement.getBoundingClientRect();
    tipElement.style.left = `${clamp(event.clientX + 14, 8, window.innerWidth - box.width - 8)}px`;
    tipElement.style.top = `${event.clientY + 18 + box.height > window.innerHeight ? event.clientY - box.height - 12 : event.clientY + 18}px`;
  });
  document.addEventListener("scroll", () => tipElement?.classList.remove("is-on"), { passive: true });
}

export function toast(message: string): void {
  if (!toastElement) {
    toastElement = document.createElement("div");
    toastElement.className = "toast";
    toastElement.setAttribute("role", "status");
    toastElement.innerHTML =
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg><span></span>';
    document.body.append(toastElement);
  }
  (toastElement.querySelector("span") as HTMLSpanElement).textContent = message;
  toastElement.classList.add("is-on");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toastElement?.classList.remove("is-on"), 1600);
}

export async function copyText(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // clipboard can be unavailable (insecure origin); the toast still confirms the intent
  }
  toast("Copied to clipboard");
}

/** The copy button of a `.code` block. `text` is what lands on the clipboard. */
export function CopyButton({ text, label = "Copy", className = "copy" }: { text: string | (() => string); label?: ReactNode; className?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className={`${className}${done ? " is-done" : ""}`}
      onClick={() => {
        void copyText(typeof text === "function" ? text() : text);
        setDone(true);
        window.setTimeout(() => setDone(false), 1300);
      }}
    >
      {done ? "Copied" : label}
    </button>
  );
}

/** A code block with an optional title bar and a copy button. `children` is the highlighted markup. */
export function Code({ title, text, children }: { title?: string; text: string; children?: ReactNode }) {
  return (
    <div className="code">
      {title && (
        <div className="code-h">
          <span>{title}</span>
        </div>
      )}
      <CopyButton text={text} />
      <pre>{children ?? text}</pre>
    </div>
  );
}

/** Fade-and-rise for every `.rv` element under the page, once, as it scrolls into view. */
export function useReveal(key: unknown): void {
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) =>
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("in");
            observer.unobserve(entry.target);
          }
        }),
      { threshold: 0.14, rootMargin: "0px 0px -6% 0px" },
    );
    document.querySelectorAll(".rv:not(.in)").forEach((node) => observer.observe(node));
    return () => observer.disconnect();
  }, [key]);
}

/** True once the element has been on screen (and stays true), or tracks visibility when `once` is false. */
export function useInView<T extends Element>(ref: RefObject<T | null>, threshold = 0.3, once = true): boolean {
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const observer = new IntersectionObserver(
      (entries) =>
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            setSeen(true);
            if (once) observer.disconnect();
          } else if (!once) setSeen(false);
        }),
      { threshold },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [ref, threshold, once]);
  return seen;
}

/** A number that eases to its target instead of jumping. */
export function useTween(target: number, milliseconds = 420): number {
  const [value, setValue] = useState(target);
  const from = useRef(target);
  useEffect(() => {
    const start = from.current;
    if (start === target) return;
    const began = performance.now();
    let frame = 0;
    const tick = (now: number) => {
      const k = clamp((now - began) / milliseconds, 0, 1);
      const eased = 1 - Math.pow(1 - k, 3);
      const next = start + (target - start) * eased;
      from.current = next;
      setValue(next);
      if (k < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target, milliseconds]);
  return value;
}

/** The same, for a vector of numbers (a ladder morphing into another). */
export function useTweens(target: number[], milliseconds = 420): number[] {
  const [value, setValue] = useState(target);
  const from = useRef(target);
  const key = target.join(",");
  useEffect(() => {
    const start = from.current.length === target.length ? from.current : target;
    const began = performance.now();
    let frame = 0;
    const tick = (now: number) => {
      const k = clamp((now - began) / milliseconds, 0, 1);
      const eased = 1 - Math.pow(1 - k, 3);
      const next = target.map((end, index) => start[index] + (end - start[index]) * eased);
      from.current = next;
      setValue(next);
      if (k < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, milliseconds]);
  return value;
}

/** The probability scale: a graduated ruler, a needle for the oracle, a ring for the public reference. */
export function Scale({ oracle, reference, labels = false, tipHtml }: { oracle: number; reference: number; labels?: boolean; tipHtml?: string }) {
  return (
    <div className="scale" data-tip={tipHtml}>
      <div className="scale-track" />
      <div className="scale-fill" style={{ width: `${oracle}%` }} />
      <div className="scale-ref" style={{ left: `${reference}%` }} />
      <div className="scale-needle" style={{ left: `${oracle}%` }} />
      {labels && (
        <div className="scale-labels">
          <span>0</span>
          <span>25</span>
          <span>50</span>
          <span>75</span>
          <span>100%</span>
        </div>
      )}
    </div>
  );
}

/** A segmented control. */
export function Seg<T extends string>({
  value,
  options,
  onChange,
  mono,
  label,
}: {
  value: T;
  options: { value: T; label: ReactNode }[];
  onChange: (value: T) => void;
  mono?: boolean;
  label?: string;
}) {
  return (
    <div className={`seg${mono ? " seg-mono" : ""}`} role="group" aria-label={label}>
      {options.map((option) => (
        <button key={option.value} type="button" aria-pressed={option.value === value} onClick={() => onChange(option.value)}>
          {option.label}
        </button>
      ))}
    </div>
  );
}
