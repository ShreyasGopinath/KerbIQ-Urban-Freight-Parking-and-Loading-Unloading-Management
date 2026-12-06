import type { Metadata } from "next";
import { AboutPage } from "@/components/about/AboutPage";

export const metadata: Metadata = { title: "About & licences · KerbIQ" };

export default function Page() {
  return <AboutPage />;
}
