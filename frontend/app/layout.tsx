import type { Metadata } from "next";
import "./globals.css";
import { Shell } from "@/components/shell";
import { ExperimentProvider } from "@/lib/experiment";

export const metadata: Metadata = {
  title: "Project DYAD · Research dashboard",
  description: "Longitudinal computational study of attachment-conditioned relational dynamics in autonomous LLM agents",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <ExperimentProvider>
          <Shell>{children}</Shell>
        </ExperimentProvider>
      </body>
    </html>
  );
}
