import type { ReactNode } from "react";
export const navigation = [
  "Dashboard",
  "Today",
  "Understand",
  "Watch",
  "Changes",
  "Knowledge",
] as const;
export const pageLinks = [
  "Dashboard",
  "Ask",
  "Today",
  "Changes",
  "Knowledge",
] as const;
export const pageLabels = {
  Dashboard: "Dashboard",
  Today: "Explore",
  Understand: "Code Guide",
  Changes: "Changes",
  Knowledge: "Learn",
  Ask: "Ask",
  Watch: "Tracked Rules",
};
export const atlasTabs = [
  { id: "features", label: "Features", detail: " & Flows" },
  { id: "system", label: "Architecture", detail: ", Data & Runtime" },
  { id: "ask", label: "Ask", detail: " & Saved Lessons" },
] as const;
export type AtlasTab = (typeof atlasTabs)[number]["id"];
export type AtlasView = AtlasTab | "briefing";

export function AtlasPanel({
  id,
  active,
  children,
}: {
  id: AtlasTab;
  active: AtlasView;
  children: ReactNode;
}) {
  return (
    <div
      id={`atlas-panel-${id}`}
      role="tabpanel"
      aria-labelledby={`atlas-tab-${id}`}
      // biome-ignore lint/a11y/noNoninteractiveTabindex: Tab should reach the panel before its first control.
      tabIndex={0}
      hidden={active !== id}
    >
      {active === id && children}
    </div>
  );
}

export const guideSections = {
  Dashboard: { label: "Dashboard" },
  Today: { label: "Project briefing" },
  Understand: { label: "Learn from your code" },
  Changes: { label: "Project history" },
  Watch: { label: "Tracked Rules" },
  Knowledge: { label: "Your learning library" },
};
