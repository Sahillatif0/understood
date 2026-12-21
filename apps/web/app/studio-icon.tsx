const strokes = {
  folder: "M2 6q0-2 2-2h6l3 3h7q2 0 2 2v9q0 2-2 2H4q-2 0-2-2zM2 10h20",
  history: "M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l4 2",
  ask: "M7 18l-4 3V7q0-4 4-4h10q4 0 4 4v7q0 4-4 4zM8 9h8m-8 4h5",
  save: "M6 3h12v18l-6-4-6 4z",
  jump: "M5 19L19 5M6 5h13v13",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
  plus: "M12 4v16M4 12h16",
  close: "M5 5l14 14M19 5 5 19",
  settings: "M4 6h16M4 18h16M4 12h16M8 4v4m8 2v4m-6 2v4",
  calendar: "M3 5h18v16H3zM3 10h18M8 3v4m8-4v4M7 15h1m4 0h1m4 0h1",
};
export function StudioIcon({ name }: { name: keyof typeof strokes }) {
  return (
    <svg
      width="20"
      height="20"
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="1.65"
    >
      <path d={strokes[name]} />
    </svg>
  );
}
