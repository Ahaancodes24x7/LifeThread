import { useEffect, useRef, useState } from "react";

/**
 * Microphone recording with a hard time limit. The audio stays in memory as a Blob and is handed to
 * `onDone` once, whether the user pressed stop or the limit was reached. The mic is released right after.
 */
export function useRecorder(maxSeconds = 60) {
  const supported = typeof window !== "undefined" && "MediaRecorder" in window && !!navigator.mediaDevices;
  const [state, setState] = useState<"idle" | "recording" | "denied" | "unsupported">(supported ? "idle" : "unsupported");
  const [seconds, setSeconds] = useState(0);
  const rec = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | undefined>(undefined);

  const release = () => {
    window.clearInterval(timer.current);
    rec.current?.stream.getTracks().forEach((t) => t.stop()); // turns the browser's mic indicator off
    rec.current = null;
  };
  useEffect(() => () => {
    if (rec.current) { rec.current.ondataavailable = null; rec.current.onstop = null; }
    release();
  }, []);

  const start = async (onDone: (audio: Blob | null, seconds: number) => void): Promise<boolean> => {
    if (!supported || rec.current) return false;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      setState("denied");
      return false;
    }
    const type = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"].find((t) => MediaRecorder.isTypeSupported(t));
    const r = new MediaRecorder(stream, type ? { mimeType: type, audioBitsPerSecond: 32000 } : undefined);
    const chunks: Blob[] = [];
    const t0 = Date.now();
    r.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
    r.onstop = () => {
      const secs = Math.round((Date.now() - t0) / 100) / 10;
      const blob = chunks.length ? new Blob(chunks, { type: r.mimeType || "audio/webm" }) : null;
      chunks.length = 0;
      release();
      setState("idle");
      onDone(blob, secs);
    };
    rec.current = r;
    r.start(250);
    setSeconds(0);
    setState("recording");
    timer.current = window.setInterval(() => {
      const s = Math.floor((Date.now() - t0) / 1000);
      setSeconds(s);
      if (s >= maxSeconds && r.state !== "inactive") r.stop();
    }, 250);
    return true;
  };

  const stop = () => { if (rec.current && rec.current.state !== "inactive") rec.current.stop(); };

  return { state, seconds, start, stop, maxSeconds };
}
