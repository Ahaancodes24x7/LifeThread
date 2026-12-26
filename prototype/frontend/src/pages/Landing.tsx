import { FaMicrophone, FaPlay, FaShieldAlt, FaUserFriends } from "react-icons/fa";
import { FiArrowUpRight } from "react-icons/fi";
import { IoSpeedometerOutline } from "react-icons/io5";
import { HeroArt, Wave } from "../components/Art";
import { Footer, Nav } from "../components/Nav";
import { useT } from "../lib/i18n";
import { Link } from "../lib/router";

const JOURNEY: { icon: JSX.Element; k: "graph" | "stories" | "mirror" | "circle" | "bridge"; hot?: boolean; to: string }[] = [
  { icon: <FaMicrophone />, k: "graph", to: "/app" },
  { icon: <FaPlay />, k: "stories", hot: true, to: "/stories?demo" },
  { icon: <IoSpeedometerOutline />, k: "mirror", to: "/app?demo&focus=mirror" },
  { icon: <FaUserFriends />, k: "circle", to: "/circle?demo" },
  { icon: <FaShieldAlt />, k: "bridge", to: "/bridge?demo" },
];

export function Landing() {
  const t = useT();
  return (
    <div className="page landing">
      <Nav landing />
      <main>
        <section className="hero" id="home">
          <div className="hero-copy">
            <h1>{t("hero.title.a")}<em>{t("hero.title.em")}</em>{t("hero.title.b")}</h1>
            <div className="cta-row">
              <Link to="/auth?tab=signup" className="btn-gold lg">{t("hero.start")} <FiArrowUpRight aria-hidden /></Link>
              <Link to="/demo" className="btn-outline lg"><span className="play" aria-hidden><FaPlay /></span> {t("hero.demo")}</Link>
            </div>
            <p className="micro">{t("hero.micro")}</p>
          </div>
          <HeroArt />
        </section>
        <Wave />

        <section className="journey" id="how" aria-labelledby="journey-h">
          <h2 id="journey-h">{t("journey.title")}</h2>
          <ol className="journey-row">
            {JOURNEY.map((j) => (
              <li key={j.k} className={`step ${j.hot ? "hot" : ""}`}>
                <span className="step-icon" aria-hidden>{j.icon}</span>
                <b><Link to={j.to}>{t(`j.${j.k}.t`)}</Link></b>
                <p>{t(`j.${j.k}.d`)}</p>
                <span className="status">{t("journey.live")}</span>
              </li>
            ))}
          </ol>
        </section>

      </main>
      <Footer />
    </div>
  );
}
