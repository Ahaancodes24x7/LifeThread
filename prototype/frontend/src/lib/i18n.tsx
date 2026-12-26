/** UI language: English or Hindi. Covers navigation, the landing page, the footer, Care Circle and the
 *  Protection Bridge. Other screens stay in English for now. Hindi strings need a review by a native
 *  speaker before a pilot. Numbers and money are always shown the same way in both languages. */
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export type Lang = "en" | "hi";
const KEY = "lifethread.lang";

const STRINGS = {
  // navigation
  "nav.home": ["Home", "होम"],
  "nav.how": ["How it works", "यह कैसे काम करता है"],
  "nav.demo": ["Demo", "डेमो"],
  "nav.stories": ["Stories", "कहानियाँ"],
  "nav.about": ["About", "हमारे बारे में"],
  "nav.prototype": ["Prototype", "प्रोटोटाइप"],
  "nav.bridge": ["Bridge", "ब्रिज"],
  "nav.circle": ["Circle", "सर्कल"],
  "nav.privacy": ["Privacy & security", "निजता और सुरक्षा"],
  "nav.login": ["Log in", "लॉग इन"],
  "nav.signout": ["Sign out", "साइन आउट"],
  "nav.try": ["Try Prototype", "प्रोटोटाइप आज़माएँ"],
  "nav.menu": ["Menu", "मेन्यू"],
  "nav.lang": ["हिन्दी", "English"],
  "nav.lang_label": ["Switch to Hindi", "Switch to English"],
  "skip": ["Skip to content", "मुख्य सामग्री पर जाएँ"],

  // landing
  "hero.title.a": ["Your Future Has ", "आपके भविष्य में "],
  "hero.title.em": ["People", "लोग"],
  "hero.title.b": [" in It.", " हैं।"],
  "hero.start": ["Start Your Story", "अपनी कहानी शुरू करें"],
  "hero.demo": ["Watch Demo", "डेमो देखें"],
  "hero.micro": ["No salary or health questions to sign up. See the full demo on phone, tablet and laptop without an account.",
    "साइन अप के लिए वेतन या सेहत से जुड़े सवाल नहीं। पूरा डेमो फ़ोन, टैबलेट और लैपटॉप पर बिना खाते के देखें।"],
  "journey.title": ["The LifeThread Journey", "LifeThread का सफ़र"],
  "journey.live": ["Live in prototype", "प्रोटोटाइप में उपलब्ध"],
  "j.graph.t": ["Promise Graph", "वादों का नक्शा"],
  "j.graph.d": ["Say or type who relies on you, in your own words. You confirm every card.",
    "अपने शब्दों में बोलें या लिखें कि कौन आप पर निर्भर है। हर कार्ड आप ख़ुद पक्का करते हैं।"],
  "j.stories.t": ["Promise Stories", "वादों की कहानियाँ"],
  "j.stories.d": ["Short stories from your family's side, every fact traceable to what you said.",
    "आपके परिवार की नज़र से छोटी कहानियाँ। हर तथ्य वहीं से आता है जो आपने कहा।"],
  "j.mirror.t": ["Continuity Mirror", "निरंतरता दर्पण"],
  "j.mirror.d": ["A deterministic engine shows which promises are held, and which aren't.",
    "एक तय फ़ॉर्मूला दिखाता है कि कौन से वादे सुरक्षित हैं और कौन से नहीं।"],
  "j.circle.t": ["Care Circle", "केयर सर्कल"],
  "j.circle.d": ["Talk about protection with friends without ever sharing amounts.",
    "दोस्तों के साथ सुरक्षा पर बात करें, कभी कोई रकम बताए बिना।"],
  "j.bridge.t": ["Protection Bridge", "प्रोटेक्शन ब्रिज"],
  "j.bridge.d": ["An informed path to SBI Life. Advice and suitability stay with SBI Life.",
    "SBI Life तक समझ-बूझकर पहुँचने का रास्ता। सलाह और उपयुक्तता SBI Life ही तय करता है।"],

  // footer
  "footer.text": ["Team Obsidian, TIET Patiala. A concept prototype for SBI Life IdeationX 3.0. Not an insurance product or quote.",
    "टीम ऑब्सिडियन, TIET पटियाला। SBI Life IdeationX 3.0 के लिए एक कॉन्सेप्ट प्रोटोटाइप। यह कोई बीमा उत्पाद या कोटेशन नहीं है।"],
  "footer.privacy": ["Privacy Notice", "निजता सूचना"],
  "footer.terms": ["Terms", "शर्तें"],
  "footer.controls": ["Your data controls", "आपके डेटा के नियंत्रण"],

  // common
  "phase3": ["Phase 3 prototype", "फ़ेज़ 3 प्रोटोटाइप"],
  "back_graph": ["Back to my graph", "मेरे नक्शे पर वापस"],
  "loading": ["Loading…", "लोड हो रहा है…"],

  // bridge
  "bridge.title": ["Protection Bridge", "प्रोटेक्शन ब्रिज"],
  "bridge.sub": ["What your own map suggests looking for, in plain words, before you talk to SBI Life.",
    "SBI Life से बात करने से पहले, आपका अपना नक्शा क्या देखने को कहता है, आसान शब्दों में।"],
  "bridge.look": ["What to look for", "किन बातों पर ध्यान दें"],
  "bridge.kinds": ["Kinds of term cover, in plain words", "टर्म कवर के प्रकार, आसान शब्दों में"],
  "bridge.relates": ["Relates to your map", "आपके नक्शे से जुड़ा"],
  "bridge.maybe": ["May relate", "शायद जुड़ा हो"],
  "bridge.neutral": ["Less related", "कम जुड़ा हुआ"],
  "bridge.cost": ["A choice about cost", "लागत से जुड़ा विकल्प"],
  "bridge.good": ["Good to know", "जानने लायक"],
  "bridge.more": ["Good to know, and what to ask", "जानने लायक बातें और पूछने के सवाल"],
  "bridge.ask": ["Questions to ask SBI Life", "SBI Life से पूछने के सवाल"],
  "bridge.share": ["Share pack", "शेयर पैक"],
  "bridge.share_sub": ["Pick exactly what goes in. It is made in your browser; we never receive it.",
    "ख़ुद चुनें कि इसमें क्या जाए। यह आपके ब्राउज़र में बनता है; हमें यह कभी नहीं मिलता।"],
  "bridge.handoff": ["Continue on SBI Life", "SBI Life पर आगे बढ़ें"],
  "bridge.handoff_t": ["Talk to SBI Life", "SBI Life से बात करें"],
  "bridge.empty": ["Map who relies on you first. The Bridge works from your own Promise Graph.",
    "पहले नक्शा बनाएँ कि कौन आप पर निर्भर है। ब्रिज आपके अपने नक्शे से काम करता है।"],

  // circle
  "circle.title": ["Care Circle", "केयर सर्कल"],
  "circle.sub": ["A small group of friends who keep each other company on this. No amounts, no maps, no purchases. Ever.",
    "दोस्तों का एक छोटा समूह जो इस राह में एक-दूसरे का साथ देता है। कोई रकम नहीं, कोई नक्शा नहीं, कोई ख़रीद नहीं। कभी नहीं।"],
  "circle.never": ["What a circle never sees", "सर्कल को क्या कभी नहीं दिखता"],
  "circle.create": ["Start a circle", "सर्कल शुरू करें"],
  "circle.join": ["Join with a code", "कोड से जुड़ें"],
  "circle.pacts": ["Pacts", "संकल्प"],
  "circle.members": ["People", "लोग"],
  "circle.notes": ["Notes for you", "आपके लिए संदेश"],
  "circle.signin": ["Sign in to start or join a circle", "सर्कल शुरू करने या जुड़ने के लिए साइन इन करें"],
} as const;

export type Key = keyof typeof STRINGS;

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({ lang: "en", setLang: () => {} });

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem(KEY) === "hi" ? "hi" : "en"));
  useEffect(() => {
    localStorage.setItem(KEY, lang);
    document.documentElement.lang = lang;
  }, [lang]);
  return <Ctx.Provider value={{ lang, setLang }}>{children}</Ctx.Provider>;
}

export function useLang() {
  return useContext(Ctx);
}

export function useT() {
  const { lang } = useContext(Ctx);
  return (k: Key) => STRINGS[k][lang === "hi" ? 1 : 0];
}
