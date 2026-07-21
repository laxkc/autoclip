"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import SettingsPopover from "@/components/SettingsPopover";

const LINKS = [
  { href: "/", label: "Library" },
  { href: "/exports", label: "Content Lines" },
];

export default function Nav() {
  const path = usePathname();
  return (
    <header className="sticky top-0 z-40 border-b border-neutral-800/80 bg-neutral-950/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3.5">
        <Link href="/" className="flex items-center" aria-label="AutoClip home">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/autoclip-logo-dark.svg" alt="AutoClip" className="h-7 w-auto" />
        </Link>
        <nav className="flex items-center gap-1 text-sm">
          {LINKS.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className={`rounded-md px-3 py-1.5 transition-colors ${
                path === l.href
                  ? "bg-neutral-800 text-white"
                  : "text-neutral-400 hover:bg-neutral-900 hover:text-white"
              }`}
            >
              {l.label}
            </Link>
          ))}
          <Link
            href="/new"
            className="ml-2 rounded-md bg-amber-500 px-3.5 py-1.5 font-medium text-neutral-950 transition-colors hover:bg-amber-400"
          >
            + New video
          </Link>
          <SettingsPopover />
        </nav>
      </div>
    </header>
  );
}
