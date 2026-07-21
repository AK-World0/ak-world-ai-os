import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Astra AI",
  description: "Astra AI conversational intelligence"
};

export default function AstraLayout({ children }: Readonly<{ children: ReactNode }>) {
  return children;
}
