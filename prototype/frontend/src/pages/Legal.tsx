import { Footer, Nav } from "../components/Nav";
import { Link } from "../lib/router";

const VERSION = "2026-12-v1";

export function Legal({ doc }: { doc: "privacy" | "terms" }) {
  return (
    <div className="page inner">
      <Nav />
      <main className="narrow">
        <article className="card-cream legal">
          <p className="draft">Prototype draft, version {VERSION}. To be reviewed by counsel before any real launch</p>
          {doc === "privacy" ? <PrivacyNotice /> : <Terms />}
        </article>
      </main>
      <Footer />
    </div>
  );
}

function PrivacyNotice() {
  return (
    <>
      <h1>Privacy Notice</h1>
      <p>LifeThread is a concept prototype by Team Obsidian (TIET Patiala) for SBI Life IdeationX 3.0. This notice explains, in plain words,
        what personal data the prototype handles, why, and the rights you have under India’s Digital Personal Data Protection Act, 2023.</p>

      <h2>What we collect for your account</h2>
      <ul>
        <li><b>Your name</b>, to address you.</li>
        <li><b>A verified email address or mobile number</b> (you can add backups), to sign you in, recover your account, and alert you to new sign-ins.</li>
        <li><b>Consent records</b>: what you agreed to, which version, and when.</li>
        <li><b>Security records</b>: active sessions and 90 days of sign-in history: time, sign-in method, a browser/OS label and the first part of your IP address.</li>
        <li><b>Passkey public keys</b> if you add a passkey (your device keeps the private key), and a password hash only if you choose to set a password.</li>
      </ul>
      <p>We do <b>not</b> ask for salary, income, loans, family details, health or any financial information to create an account.</p>

      <h2>Your Promise Graph</h2>
      <p>The people and amounts you map stay in your browser’s storage on this device. To show the Continuity Mirror, the graph is sent to our
        calculator, which returns a result and keeps nothing. Browser storage is not encrypted by us: anyone with access to your device profile
        could read it. You can clear it any time from Privacy &amp; security.</p>

      <h2>Speaking your story</h2>
      <p>If you use the microphone, the recording (up to 60 seconds) is sent to the LifeThread server, turned into text in memory by an
        open-source speech model running on that server, and discarded when the request ends. We never save the audio and it is not sent to
        anyone else. The text appears in your story box for you to check before anything is read.</p>

      <h2>Reading with AI (optional, off by default)</h2>
      <p>If you tick “Read it with AI” for a story, or “Polish the wording with AI” on Promise Stories, that one request is sent to Anthropic,
        which acts as our AI processor. For story reading it receives your story text; for wording it receives scene wording and names, never
        amounts. LifeThread does not store the request or the reply. Anthropic handles it under its commercial terms and may retain it for a
        limited period for safety and abuse monitoring; it does not use API data to train its models by default. Every amount the AI reports
        is checked against your exact words, and you still confirm each card.</p>

      <h2>Promise Stories</h2>
      <p>Stories are made on request from the graph your browser sends, and are not stored. Every number in a story is linked to where it came
        from: your own words, a value you entered, or the calculator’s result.</p>

      <h2>Family voice notes</h2>
      <p>A family member can record a short note on your device, after reading and ticking three consent statements themselves. The note is
        stored only in this browser (IndexedDB) and never uploaded. Either of you can delete it from the story or from Privacy &amp; security,
        and deleting your account clears them from this device too.</p>

      <h2>Care Circle</h2>
      <p>If you start or join a circle, we keep the circle's name, the name you choose to show in it, the pacts started, whether you marked
        your own part done (and whether you chose to let the circle see that), and the notes sent to you. This is kept in a separate database
        under a pseudonym made from your account with a secret key; it holds no contact details. A circle has no place for amounts, your graph,
        your cover or anything you buy. Leaving a circle removes your marks and notes from it; deleting your account leaves every circle.</p>

      <h2>Protection Bridge and Share packs</h2>
      <p>The Bridge works out what to look for from the graph your browser sends, and stores nothing. A Share pack is made in your browser
        from items you tick; we never receive it. If you are signed in, your consent ledger records that you made one, the kinds of item in it
        (for example "Promises (2)") and who you said it was for. The "Continue on SBI Life" link opens SBI Life's website and sends no
        information about you; it carries only a tag saying the visit came from LifeThread.</p>

      <h2>Consent ledger</h2>
      <p>Each consent you give or withdraw, and each optional use of your data (such as an AI request), is added to a ledger you can see in
        Privacy &amp; security. Entries are never edited: a withdrawal is a new entry. Each entry is chained to the one before it, so a change
        would show.</p>

      <h2>Anonymous usage counts (optional, off by default)</h2>
      <p>If you turn this on, your browser tells us when a step is used, such as "Bridge opened". We keep only the day, the step's name and a
        running count. We don't store your account, a device identifier or your IP address with it, and we report any count under 5 as
        "fewer than 5". You can turn it off at any time.</p>

      <h2>Installing the app</h2>
      <p>If you install LifeThread on your phone or computer, your browser keeps a copy of the app's own files so it opens without a
        connection. It never keeps copies of your account data or anything from our API.</p>

      <h2>How we protect it</h2>
      <ul>
        <li>Names and contact details are encrypted in our database with AES-256-GCM; contacts are looked up through a keyed hash.</li>
        <li>One-time codes, session tokens and sign-up tickets are stored only as keyed hashes. Passwords use Argon2id.</li>
        <li>Session cookies are HttpOnly and SameSite=Strict, expire after 30 minutes idle (unless you ask to stay signed in) and are protected against cross-site requests.</li>
        <li>Sign-in attempts and code requests are rate-limited; codes expire after 5 minutes and stop working after 5 wrong tries.</li>
        <li>Encryption in transit depends on the site being served over HTTPS. The local prototype runs over plain HTTP on your own computer; a hosted version must use HTTPS.</li>
        <li>We do not claim end-to-end encryption: our server can decrypt your contact details in order to send you codes.</li>
      </ul>

      <h2>Who we share it with</h2>
      <p>No one, except Anthropic for the one AI request you opt into (above). The prototype uses no third-party analytics, advertising,
        fonts or scripts; the optional usage counts above stay on our own server. A production version would use an SMS gateway and an
        email provider only to deliver codes and alerts, under contract as data processors. We send nothing to SBI Life. A Share pack goes
        only where you send it yourself.</p>

      <h2>How long we keep it</h2>
      <ul>
        <li>Account data: until you delete your account.</li>
        <li>Sign-in history: 90 days. Expired codes: deleted within an hour.</li>
        <li>Consent ledger: as long as your account exists.</li>
        <li>Care Circle: until you leave the circle or delete your account. A circle is deleted when its last member leaves.</li>
        <li>Usage counts: daily totals with nothing that identifies anyone.</li>
        <li>After deletion we keep only a receipt ID and date, with no personal data.</li>
      </ul>

      <h2>Your rights</h2>
      <p>You can <Link to="/privacy">view, download, correct and delete</Link> your data at any time, withdraw optional consent (product updates) with one tap,
        and raise a grievance. Under the DPDP Act you may also nominate someone to exercise these rights if you die or become incapacitated.
        Grievance contact for the prototype: Team Obsidian, TIET Patiala (to be replaced by a named Grievance Officer before launch).
        If unresolved, you may approach the Data Protection Board of India.</p>

      <h2>Age</h2>
      <p>LifeThread is meant for adults (18+). We don’t knowingly create accounts for children.</p>
    </>
  );
}

function Terms() {
  return (
    <>
      <h1>Terms of Use</h1>
      <ol>
        <li><b>What this is.</b> LifeThread is a concept prototype that helps you map who relies on you and see how much of that is already protected. It is not insurance, not a quote, and not financial advice.</li>
        <li><b>Calculations.</b> The Continuity Mirror uses a fixed, published formula and the assumptions you can see and change. Results are estimates for reflection, not recommendations.</li>
        <li><b>Insurance decisions.</b> Any product information, suitability assessment, underwriting and policy issuance would be handled only by SBI Life or its authorised advisors.</li>
        <li><b>Your account.</b> Keep access to your email or mobile secure. Never share one-time codes. LifeThread will never ask for them. Tell us if you suspect misuse; you can sign out every session yourself.</li>
        <li><b>Acceptable use.</b> Don’t try to access other people’s accounts, overload the service, or enter information about others that they wouldn’t expect you to share.</li>
        <li><b>Your data.</b> Our <Link to="/legal/privacy">Privacy Notice</Link> explains what we collect and your controls. You can delete your account at any time.</li>
        <li><b>Prototype status.</b> Features may change or be removed, and the service may be unavailable. We may update these terms; if we do, we’ll ask you to accept the new version.</li>
      </ol>
    </>
  );
}
