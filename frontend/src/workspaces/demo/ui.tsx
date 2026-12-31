import React, { useEffect, useRef } from "react";
const shape: Record<string, React.ReactNode> = {
  home: (
    <>
      <rect x="3" y="3" width="7" height="9" rx="1.3" />
      <rect x="14" y="3" width="7" height="5" rx="1.3" />
      <rect x="3" y="16" width="7" height="5" rx="1.3" />
      <rect x="14" y="12" width="7" height="9" rx="1.3" />
    </>
  ),
  assets: (
    <>
      <path d="M3 7h16a2 2 0 0 1 2 2v10H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h12v3" />
      <path d="M21 11h-6v5h6" />
      <circle cx="17" cy="13.5" r=".6" />
    </>
  ),
  opportunities: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="m16 8-2.6 5.4L8 16l2.6-5.4Z" />
    </>
  ),
  watchlist: <path d="M6 3h12v18l-6-4-6 4Z" />,
  market: (
    <>
      <path d="M3 3v18h18M6 15l4-5 4 2 6-7" />
    </>
  ),
  assistant: (
    <>
      <path d="m12 2 2.3 6.4L21 11l-6.7 2.4L12 20l-2.4-6.6L3 11l6.6-2.6ZM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8Z" />
    </>
  ),
  monitor: (
    <>
      <path d="M5 16h14l-2-4V9a5 5 0 0 0-10 0v3ZM10 20h4" />
    </>
  ),
  lab: (
    <>
      <path d="M9 3h6m-5 0v6L4 19a1 1 0 0 0 1 2h14a1 1 0 0 0 1-2l-6-10V3M8 14h8" />
    </>
  ),
  review: (
    <>
      <path d="M5 3h13a2 2 0 0 1 2 2v15H7a3 3 0 0 1-3-3V5a2 2 0 0 1 1-2ZM7 17h13M8 7h8M8 11h6" />
    </>
  ),
  settings: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="m9.5 3 5 .1.6 2 2 .9 2.1-.7 2.3 4-1.5 1.6v2.2l1.5 1.6-2.3 4-2.1-.7-2 .9-.6 2h-5l-.6-2-2-.9-2.1.7-2.3-4L4 13.1v-2.2L2.5 9.3l2.3-4 2.1.7 2-.9Z" />
    </>
  ),
  me: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c0-7 16-7 16 0" />
    </>
  ),
  right: <path d="M5 12h14m-5-5 5 5-5 5" />,
  chev: <path d="m9 5 7 7-7 7" />,
  down: <path d="m6 9 6 6 6-6" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  sun: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2" />
    </>
  ),
  moon: <path d="M20 15a9 9 0 0 1-11-12 9.5 9.5 0 1 0 11 12Z" />,
  tick: <path d="m4 12 5 5 11-11" />,
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  source: (
    <>
      <path d="M5 3h10l4 4v14H5ZM14 3v5h5M8 12h8M8 16h6" />
    </>
  ),
  plus: <path d="M12 4v16M4 12h16" />,
  upload: (
    <>
      <path d="M12 16V3m-5 5 5-5 5 5M3 16v5h18v-5" />
    </>
  ),
  shield: (
    <>
      <path d="M12 2 3 6v6c0 5 6 8 9 10 3-2 9-5 9-10V6Z" />
      <path d="m8 12 3 3 5-6" />
    </>
  ),
  flag: (
    <>
      <path d="M5 21V3m0 1h12l-2 4 2 4H5" />
    </>
  ),
  search: (
    <>
      <circle cx="10" cy="10" r="6" />
      <path d="m15 15 5 5" />
    </>
  ),
  layers: (
    <>
      <path d="m3 7 9-5 9 5-9 5Zm0 5 9 5 9-5M3 17l9 5 9-5" />
    </>
  ),
  leaf: (
    <>
      <path d="M3 18C3 8 10 3 21 3c0 11-7 17-15 16M5 19 16 8" />
    </>
  ),
  eye: (
    <>
      <path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z" />
      <circle cx="12" cy="12" r="2.5" />
    </>
  ),
  notes: (
    <>
      <rect x="4" y="3" width="16" height="18" rx="2" />
      <path d="M8 8h8m-8 4h5" />
    </>
  ),
  charts: (
    <>
      <path d="M4 20h16M6 16V9m6 7V4m6 12v-5" />
    </>
  ),
};
export function I({ n, size = 19 }: { n: string; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {shape[n] || shape.layers}
    </svg>
  );
}
export function Brand() {
  return (
    <span className="brandMark" aria-hidden="true">
      <svg viewBox="0 0 36 36">
        <path
          d="M5 24 16 8l7 1-10 16Zm12 2 9-15 5 6-7 11Z"
          fill="currentColor"
        />
      </svg>
    </span>
  );
}
export function Spark({
  values,
  large = false,
}: {
  values: number[];
  large?: boolean;
}) {
  const w = large ? 310 : 92,
    h = large ? 88 : 28,
    lo = Math.min(...values),
    hi = Math.max(...values);
  const p = values.map((v, i) => [
    3 + (i * (w - 6)) / (values.length - 1),
    h - 4 - ((v - lo) * (h - 9)) / (hi - lo || 1),
  ]);
  const pts = p.map((x) => x.join(",")).join(" ");
  return (
    <svg
      className={large ? "spark large" : "spark"}
      viewBox={"0 0 " + w + " " + h}
      aria-hidden="true"
    >
      {large &&
        [0.2, 0.5, 0.8].map((v) => (
          <path
            key={v}
            d={"M0 " + h * v + " H" + w}
            stroke="currentColor"
            opacity=".15"
            strokeDasharray="3 5"
          />
        ))}
      {large && (
        <polygon
          points={"3," + h + " " + pts + " " + (w - 3) + "," + h}
          fill="currentColor"
          opacity=".08"
        />
      )}
      <polyline
        points={pts}
        stroke="currentColor"
        strokeWidth={large ? 2.4 : 1.7}
        fill="none"
        strokeLinejoin="round"
      />
      <circle
        cx={p.at(-1)![0]}
        cy={p.at(-1)![1]}
        r={large ? 3 : 2}
        fill="currentColor"
      />
    </svg>
  );
}
export function Tag({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: string;
}) {
  return <span className={"tag " + tone}>{children}</span>;
}
export function Empty({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="empty">
      <I n="layers" size={25} />
      <strong>{title}</strong>
      <span>{detail}</span>
    </div>
  );
}
export function Modal({
  title,
  kicker,
  children,
  onClose,
}: {
  title: string;
  kicker?: string;
  children: React.ReactNode;
  onClose: () => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const previous = document.activeElement as HTMLElement;
    const old = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    root.current?.focus();
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        close.current();
      }
      if (e.key === "Tab") {
        const els = Array.from(
          root.current?.querySelectorAll<HTMLElement>(
            'button:not(:disabled),input:not(:disabled),select,textarea,a[href],[tabindex="0"]',
          ) || [],
        );
        const first = els[0],
          last = els.at(-1);
        if (
          e.shiftKey &&
          (document.activeElement === first ||
            document.activeElement === root.current)
        ) {
          e.preventDefault();
          last?.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first?.focus();
        }
      }
    };
    document.addEventListener("keydown", handler);
    return () => {
      document.removeEventListener("keydown", handler);
      document.body.style.overflow = old;
      previous?.focus();
    };
  }, []);
  return (
    <div
      className="backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        ref={root}
        tabIndex={-1}
      >
        <div className="modalHead">
          <div className="grow">
            <small className="eyebrow">
              {kicker || "INVESTPILOT / WORKSPACE"}
            </small>
            <h2>{title}</h2>
          </div>
          <button className="iconBtn" aria-label="关闭" onClick={onClose}>
            <I n="close" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
export const money = (n: number | null, d = 2) =>
  n === null
    ? "未估值"
    : "¥" +
      n.toLocaleString("zh-CN", {
        minimumFractionDigits: d,
        maximumFractionDigits: d,
      });
export function RowTitle({
  over,
  title,
  action,
}: {
  over?: string;
  title: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="rowTitle">
      <div>
        {over && <small className="eyebrow">{over}</small>}
        <h2>{title}</h2>
      </div>
      {action}
    </div>
  );
}
