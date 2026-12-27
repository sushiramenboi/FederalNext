import Link from "next/link";
import { DataCredits, awardsSource, noticesSource } from "./data-credits";
import styles from "./landing-page.module.css";

const views = [
  {
    title: "Market overview",
    description: "Compare agency obligations, find top contractors and look up their award totals.",
    icon: "M3 3v18h19 M6 15l5-6 4 3 6-8 M16 4h5v5",
    href: "/market",
  },
  {
    title: "Upcoming opportunities",
    description: "Read Sources Sought and presolicitation notices from SAM.gov before bidding opens.",
    icon: "M7 3v4m10-4v4M3 10h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Z M7 15h4",
    href: "/market?view=upcoming",
  },
  {
    title: "Recompete Radar",
    description: "Check which contracts end soon and spot SAM.gov notices that may be related.",
    icon: "M21 12a9 9 0 1 1-9-9 M17 12a5 5 0 1 1-5-5 M12 12l8-8 M13 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0",
    href: "/market?view=recompete",
  },
];

function Arrow() {
  return (
    <svg className={styles.arrow} viewBox="0 0 24 24" width="15" height="15" aria-hidden="true">
      <path d="M5 19 19 5 M5 5h14v14" />
    </svg>
  );
}

export function LandingPage() {
  return (
    <main className={styles.shell}>
      <header className={styles.header}>
        <div className={styles.wrap}>
          <Link className={styles.brand} href="/" aria-label="Govtracts home">
            <svg width="31" height="31" viewBox="0 0 32 32" fill="currentColor" aria-hidden="true">
              <path d="M1 9 16 2l15 7v2H1zM4 13h4v12H4zm7 0h4v12h-4zm6 0h4v12h-4zm7 0h4v12h-4zM1 27h30v3H1z" />
            </svg>
            Govtracts
          </Link>
          <nav aria-label="Primary navigation">
            <Link href="/market?view=open">Opportunities</Link>
            <Link href="/market?view=recompete">Recompete Radar</Link>
          </nav>
          <Link className={styles.button} href="/market">Open dashboard <Arrow /></Link>
          <DataCredits className={styles.credit} />
        </div>
      </header>

      <section className={styles.hero} aria-labelledby="landing-title">
        <div className={styles.intro}>
          <h1 id="landing-title">Track federal Cyber/IT <span>awards &amp; opportunities</span></h1>
          <p>Find open bids and deadlines from SAM.gov. Compare awardees and obligations from USAspending.gov.</p>
          <div className={styles.actions}>
            <Link className={styles.button} href="/market?view=open">Find opportunities <Arrow /></Link>
            <Link className={styles.source} href="/market">Explore awards <Arrow /></Link>
          </div>
        </div>
        <div className={styles.skyline} aria-hidden="true" />
      </section>

      <section className={styles.wrap} aria-labelledby="research-title">
        <div className={styles.heading}>
          <h2 id="research-title">Find the signal in federal Cyber/IT awards.</h2>
          <Link href="/market">Go to the market dashboard <Arrow /></Link>
        </div>
        <div className={styles.views}>
          {views.map(({ title, description, icon, href }) => (
            <article key={title}>
              <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d={icon} /></svg>
              <h3><Link href={href}>{title} <Arrow /></Link></h3>
              <p>{description}</p>
            </article>
          ))}
        </div>
      </section>

      <footer className={styles.wrap}>
        <p>Govtracts checks the SAM.gov and USAspending.gov APIs daily.
          Our Cyber/IT filter uses NAICS codes, product and service codes, and keywords. It may miss some relevant awards and notices.</p>
        <div className={styles.sources}>
          <a href={awardsSource} target="_blank" rel="noreferrer">USAspending.gov <Arrow /></a>
          <a href={noticesSource} target="_blank" rel="noreferrer">SAM.gov <Arrow /></a>
        </div>
      </footer>
    </main>
  );
}
