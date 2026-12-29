export const LINKS = [
  { to: "/", label: "Cards", end: true },
  { to: "/search", label: "Search", end: false },
  { to: "/library", label: "Library", end: false },
  { to: "/suggestions", label: "Suggestions", end: false },
  { to: "/activity", label: "Activity", end: false },
];

export const Mark = () => (
  <svg viewBox="0 0 32 32" aria-hidden="true">
    <rect className="brand-mark" x="3" y="5" width="26" height="22" rx="3" />
    <path className="brand-line" d="M8 11h9M8 16.500h16M8 21.500h16" />
  </svg>
);

export const Sample = () => (
  <>
    <span className="status good">Read</span> <span className="status muted">Nothing found</span>{" "}
    <span className="status bad">Refused</span> <span className="stamp">Dec 28</span>
  </>
);
