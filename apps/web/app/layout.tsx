import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@xyflow/react/dist/style.css";
import "./globals.css";
import "./field-guide.css";
import "./workspace-refresh.css";
import "./workbench-layout.css";
import "./beta-workbench.css";
import "./studio.css";
import "./dashboard.css";
import "./changes-glass.css";
import "./ask-glass.css";
import "./learn-glass.css";
import "./explore-glass.css";
import "./function-trace.css";

export const metadata: Metadata = {
  title: "Understood",
  description: "Read the code behind a behavior and review what changed.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
