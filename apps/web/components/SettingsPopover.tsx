"use client";

import { useEffect, useRef, useState } from "react";
import { Settings as SettingsIcon } from "lucide-react";
import { Settings, settingsApi } from "@/lib/api";
import { useToast } from "@/components/Toast";

// Brand defaults (docs/12): set the channel's look once — applied to
// every render (caption default, motion zoom, progress bar).
export default function SettingsPopover() {
  const [open, setOpen] = useState(false);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [taste, setTaste] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  const toast = useToast();

  useEffect(() => {
    if (open && !settings)
      settingsApi.get().then(setSettings).catch(() => {});
  }, [open, settings]);

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node))
        setOpen(false);
    };
    document.addEventListener("mousedown", close);
  return () => document.removeEventListener("mousedown", close);
  }, []);

  const save = async (delta: Partial<Settings>) => {
    try {
      setSettings(await settingsApi.patch(delta));
      toast("Defaults saved — applied to new renders");
    } catch (e) {
      toast(String(e), "err");
    }
  };

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen(!open)}
        title="Brand defaults"
        className="rounded-md p-2 text-neutral-400 transition-colors hover:bg-neutral-900 hover:text-white"
      >
        <SettingsIcon size={17} />
      </button>
      {open && (
        <div className="absolute right-0 top-11 z-50 w-64 rounded-xl border border-neutral-800 bg-neutral-950 p-4 shadow-2xl shadow-black/60">
          <h3 className="mb-3 text-sm font-medium text-neutral-200">
            Brand defaults
          </h3>
          {!settings ? (
            <p className="text-xs text-neutral-500">Loading…</p>
          ) : (
            <div className="space-y-3 text-sm">
              <div>
                <span className="text-xs text-neutral-500">
                  Default caption style
                </span>
                <div className="mt-1 flex gap-1">
                  {(["hormozi", "karaoke", "minimal"] as const).map((cs) => (
                    <button
                      key={cs}
                      onClick={() => save({ caption_style_default: cs })}
                      className={`flex-1 rounded-md border px-1 py-1 text-[11px] transition-colors ${
                        settings.caption_style_default === cs
                          ? "border-amber-500 bg-amber-500/10 text-amber-300"
                          : "border-neutral-800 text-neutral-400 hover:border-neutral-600"
                      }`}
                    >
                      {cs}
                    </button>
                  ))}
                </div>
              </div>
              {(
                [
                  ["motion_zoom", "Subtle motion zoom"],
                  ["progress_bar", "Progress bar"],
                ] as const
              ).map(([key, label]) => (
                <label
                  key={key}
                  className="flex cursor-pointer items-center justify-between text-neutral-300"
                >
                  {label}
                  <input
                    type="checkbox"
                    checked={settings[key]}
                    onChange={(e) => save({ [key]: e.target.checked })}
                  />
                </label>
              ))}
              <p className="text-[11px] leading-relaxed text-neutral-600">
                Applied at render time to all new renders.
              </p>
              <button
                onClick={async () => {
                  setTaste("learning…");
                  try {
                    const r = await fetch("/api/taste/rebuild", {
                      method: "POST",
                    });
                    setTaste(r.ok ? "taste updated ✓" : "failed — need 8+ decisions");
                  } catch {
                    setTaste("failed");
                  }
                }}
                className="w-full rounded-md border border-neutral-700 px-2 py-1.5 text-xs text-neutral-300 transition-colors hover:border-amber-500 hover:text-amber-300"
              >
                Learn my taste from past decisions
              </button>
              {taste && (
                <p className="text-[11px] text-neutral-500">{taste}</p>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
