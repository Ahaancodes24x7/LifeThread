import { useEffect, useState } from "react";
import { FaBookOpen, FaMicrophone, FaRegCommentDots, FaStop } from "react-icons/fa";
import { FiArrowRight } from "react-icons/fi";
import * as api from "../api";
import { useRecorder } from "../lib/recorder";
import type { Capabilities } from "../types";

// short label on the chip; tapping it adds a sentence starter to fill in
const CHIPS: [string, string][] = [
  ["Parent support", "Main har mahine ghar pe ___ bhejti/bhejta hoon"],
  ["Education fees", "Bhai/behen ki fees ___ per year, ___ saal aur"],
  ["Loan (co-applicant)", "Mera ___ ka loan hai, ___ co-applicant hain"],
  ["Employer cover", "Company se ___ ka group cover hai"],
  ["Savings", "Savings ___ hai"],
];

interface Props {
  busy: boolean;
  caps: Capabilities | null;
  readerNote: string | null;
  initialStory?: string;
  onRead: (story: string, useAi: boolean) => void;
  onSample: () => void;
}

export function StoryInput({ busy, caps, readerNote, initialStory, onRead, onSample }: Props) {
  const [story, setStory] = useState("");
  useEffect(() => { if (initialStory) setStory(initialStory); }, [initialStory]);
  const [useAi, setUseAi] = useState(false); // off by default, every visit
  const [voiceMsg, setVoiceMsg] = useState<string | null>(null);
  const [transcribing, setTranscribing] = useState(false);
  const rec = useRecorder(caps?.stt_max_seconds ?? 60);

  const startVoice = async () => {
    setVoiceMsg(null);
    const ok = await rec.start(async (audio) => {
      if (!audio) { setVoiceMsg("Nothing was recorded. Try again?"); return; }
      setTranscribing(true);
      try {
        const r = await api.transcribe(audio);
        if (!r.text.trim()) setVoiceMsg("We couldn't hear any words. Try again a little closer to the mic.");
        else {
          setStory((s) => (s.trim() ? `${s.trim()} ` : "") + r.text.trim());
          setVoiceMsg("Added what we heard. Check it, fix anything that's off, then read it.");
        }
      } catch (e) { setVoiceMsg((e as Error).message); }
      finally { setTranscribing(false); }
    });
    if (!ok && rec.state !== "unsupported") setVoiceMsg("Microphone access was blocked. You can allow it in the browser's address bar, or type instead.");
  };

  const voiceOn = !!caps?.stt && rec.state !== "unsupported";

  return (
    <section className="panel story" id="story">
      <h2 className="h-icon"><FaRegCommentDots aria-hidden /> Tell it like you'd tell a friend</h2>
      <p className="muted">
        Who relies on you, and what do you already have? English, Hindi or Hinglish. Nothing is saved
        until you confirm each card.
      </p>
      <div className="story-box">
        <textarea
          value={story}
          onChange={(e) => setStory(e.target.value)}
          rows={5}
          maxLength={4000}
          placeholder="e.g. I send 15k a month home for 10 years. My home loan is 40 lakh, papa is co-applicant…"
          aria-label="Your story"
        />
        {voiceOn && (
          rec.state === "recording" ? (
            <button type="button" className="mic on" onClick={rec.stop} aria-label="Stop recording">
              <FaStop aria-hidden /> <span>{rec.seconds}s / {rec.maxSeconds}s</span>
            </button>
          ) : (
            <button type="button" className="mic" onClick={startVoice} disabled={busy || transcribing}
              aria-label="Speak your story">
              <FaMicrophone aria-hidden /> <span className="mic-label">{transcribing ? "Listening back…" : "Speak"}</span>
            </button>
          )
        )}
      </div>
      {voiceOn && (rec.state === "recording" || voiceMsg) && (
        <p className="tiny voice-note" role="status">
          {rec.state === "recording"
            ? "Recording. The audio goes to the LifeThread server, is turned into text in memory, and is not kept."
            : voiceMsg}
        </p>
      )}
      <div className="chips" aria-label="Sentence starters">
        {CHIPS.map(([label, text]) => (
          <button key={label} type="button" className="chip" title={text}
            onClick={() => setStory((s) => (s ? `${s.trim()} ` : "") + text)}>
            {label}
          </button>
        ))}
      </div>

      {caps?.llm && (
        <label className="ai-opt">
          <input type="checkbox" checked={useAi} onChange={(e) => setUseAi(e.target.checked)} />
          <span>
            <b>Read it with AI this time</b> (better with mixed Hinglish). Your story text is sent to Anthropic, our AI
            processor, for this one reading and is not stored by LifeThread. Every amount it finds is checked against
            your exact words, and you still confirm each card.
          </span>
        </label>
      )}

      <div className="row story-actions">
        <button className="primary lg-btn" disabled={busy || transcribing || rec.state === "recording" || !story.trim()}
          onClick={() => onRead(story, !!caps?.llm && useAi)}>
          {busy ? "Reading…" : <>Read my story <FiArrowRight aria-hidden className="nudge" /></>}
        </button>
        <button className="ghost" onClick={onSample} disabled={busy}>
          <FaBookOpen aria-hidden /> Load sample (Ritika, 23, illustrative)
        </button>
      </div>
      <p className="tiny muted">
        {readerNote ?? (voiceOn
          ? `Voice: ${caps?.stt_engine}. Reader: built-in rules${caps?.llm ? ", or AI if you tick the box" : ""}.`
          : `Reader: built-in rules${caps?.llm ? ", or AI if you tick the box" : ""}. Voice input isn't available in this browser or server.`)}
      </p>
    </section>
  );
}
