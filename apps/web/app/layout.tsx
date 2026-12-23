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
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          // biome-ignore lint/security/noDangerouslySetInnerHtml: Static pre-paint theme initializer prevents light/dark flash.
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var t=localStorage.getItem("understood:theme");if(t!=="light"&&t!=="dark"){t=matchMedia("(prefers-color-scheme:dark)").matches?"dark":"light"}document.documentElement.dataset.theme=t}catch(e){}})()`,
          }}
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
