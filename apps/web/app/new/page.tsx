"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export default function NewVideoPage() {
  const router = useRouter();
  const [tab, setTab] = useState<"upload" | "youtube">("upload");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [focusHint, setFocusHint] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const submit = async () => {
    setError("");
    setNotice("");
    setBusy(true);
    try {
      if (tab === "upload") {
        if (!file) throw new Error("Choose a video file first.");
        const form = new FormData();
        form.append("file", file);
        form.append("rights", "owned");
        form.append("focus_hint", focusHint);
        const res = await api.upload(form);
        router.push(`/videos/${res.video_id}`);
      } else {
        if (!url.trim()) throw new Error("Paste a YouTube link first.");
        const res = await api.youtube({
          url: url.trim(),
          claim: "owned",
          focus_hint: focusHint,
        });
        router.push(`/videos/${res.video_id}`);
      }
    } catch (e) {
      setError(String(e));
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="mb-1 text-2xl font-semibold">New video</h1>
      <p className="mb-6 text-sm text-neutral-500">
        AutoClip finds the best moments in every category and turns them into
        ready-to-post vertical clips.
      </p>

      <div className="mb-6 flex gap-2">
        {(["upload", "youtube"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`rounded-md px-4 py-2 text-sm font-medium transition-colors ${
              tab === t
                ? "bg-neutral-100 text-neutral-950"
                : "bg-neutral-900 text-neutral-300 hover:bg-neutral-800"
            }`}
          >
            {t === "upload" ? "Upload file" : "YouTube link"}
          </button>
        ))}
      </div>

      {tab === "upload" ? (
        <>
          <label className="mb-6 block cursor-pointer rounded-xl border border-dashed border-neutral-700 p-12 text-center transition-colors hover:border-amber-500">
            <input
              type="file"
              accept="video/*"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            {file ? (
              <span className="font-medium text-neutral-100">{file.name}</span>
            ) : (
              <>
                <span className="mb-1 block text-neutral-300">
                  Click to choose a video file
                </span>
                <span className="text-xs text-neutral-500">
                  MP4, MOV — your own footage
                </span>
              </>
            )}
          </label>
        </>
      ) : (
        <>
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://youtube.com/watch?v=…"
            className="mb-6 w-full rounded-md border border-neutral-700 bg-neutral-900 px-4 py-3 text-sm outline-none focus:border-amber-500"
          />
        </>
      )}

      <label className="mb-8 block">
        <span className="text-sm text-neutral-300">
          Focus <span className="text-neutral-500">(optional)</span>
        </span>
        <input
          value={focusHint}
          onChange={(e) => setFocusHint(e.target.value)}
          placeholder='e.g. "emphasize funny moments" or "clips for a cooking audience"'
          className="mt-1.5 w-full rounded-md border border-neutral-700 bg-neutral-900 px-4 py-3 text-sm outline-none transition-colors focus:border-amber-500"
        />
        <span className="mt-1.5 block text-xs text-neutral-500">
          The AI studies the video first and invents the best clip categories
          for it — use this only to steer that judgement.
        </span>
      </label>

      {error && <p className="mb-4 text-sm text-red-400">{error}</p>}
      {notice && <p className="mb-4 text-sm text-amber-300">{notice}</p>}

      <button
        onClick={submit}
        disabled={busy}
        className="rounded-md bg-amber-500 px-6 py-3 font-medium text-neutral-950 transition-colors hover:bg-amber-400 disabled:opacity-50"
      >
        {busy ? "Submitting…" : "Find clips"}
      </button>
    </div>
  );
}
