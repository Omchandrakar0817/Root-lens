import type { Metadata } from "next";
import { ToastProvider } from "@/components/ui";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "RootLens — Website and server monitoring", template: "%s · RootLens" },
  description: "Website and server monitoring with incident detection and evidence-based root cause analysis.",
  icons: {
    icon: "/rootlens-logo.svg",
    shortcut: "/rootlens-logo.svg",
    apple: "/rootlens-logo.png",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning data-scroll-behavior="smooth">
      <body>
        <script
          dangerouslySetInnerHTML={{
            __html: `try{var t=localStorage.getItem("theme");var d=t==="light"?false:t==="dark"?true:matchMedia("(prefers-color-scheme: dark)").matches;if(d)document.documentElement.classList.add("dark");var a={indigo:["67","82","205"],cyan:["3","105","131"],emerald:["4","120","87"],violet:["109","40","217"],rose:["190","18","60"]};var p=localStorage.getItem("accent");if(!a[p])p="indigo";document.documentElement.style.setProperty("--brand-rgb",a[p].join(" "))}catch(e){document.documentElement.style.setProperty("--brand-rgb","67 82 205")}document.documentElement.classList.add("js");`,
          }}
        />
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[200] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-brand">Skip to content</a>
        <ToastProvider>{children}</ToastProvider>
      </body>
    </html>
  );
}
