"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export default function NewVideoPage() {
  const router = useRouter();
  const [tab, setTab] = useState<"upload" | "youtube">("upload");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [myChannel, setMyChannel] = useState(false);
  const [notMine, setNotMine] = useState(false);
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
        // uploading your own file is the default case; the footnote
        // checkbox flips it to analysis-only (no render/export)
        form.append("rights", notMine ? "analysis_only" : "owned");
        form.append("focus_hint", focusHint);
        const res = await api.upload(form);
        router.push(`/videos/${res.video_id}`);
      } else {
        if (!url.trim()) throw new Error("Paste a YouTube link first.");
        const res = await api.youtube({
          url: url.trim(),
          claim: myChannel ? "owned" : "analysis_only",
          focus_hint: focusHint,
        });
        if (!res.render_allowed) {
          setNotice(
            "Not your video and not Creative Commons — running as analysis-only: you'll get the full moment report, but no clips can be rendered or exported.",
          );
          setTimeout(() => router.push(`/videos/${res.video_id}`), 3000);
        } else {
          router.push(`/videos/${res.video_id}`);
        }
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
          <label className="mb-2 block cursor-pointer rounded-xl border border-dashed border-neutral-700 p-12 text-center transition-colors hover:border-amber-500">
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
          <label className="mb-6 flex items-center gap-2 text-xs text-neutral-500">
            <input
              type="checkbox"
              checked={notMine}
              onChange={(e) => setNotMine(e.target.checked)}
            />
            This isn&apos;t my video — analyze only, don&apos;t export clips
          </label>
        </>
      ) : (
        <>
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://youtube.com/watch?v=…"
            className="mb-2 w-full rounded-md border border-neutral-700 bg-neutral-900 px-4 py-3 text-sm outline-none focus:border-amber-500"
          />
          <label className="mb-6 flex items-center gap-2 text-sm text-neutral-300">
            <input
              type="checkbox"
              checked={myChannel}
              onChange={(e) => setMyChannel(e.target.checked)}
            />
            This is my channel / I have rights to this video
            <span className="text-xs text-neutral-500">
              (otherwise: analysis-only unless it&apos;s Creative Commons)
            </span>
          </label>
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
