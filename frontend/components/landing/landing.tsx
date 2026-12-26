"use client";

import Link from "next/link";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { Artwork } from "./artwork";
import { Walkthrough } from "./walkthrough";
import styles from "./landing.module.css";

const chapters = ["Design the flow", "Execute each step", "Review the run"];
const chapterDescriptions = [
  "Set up an agent and choose the workflow it will run.",
  "Follow each step as the workflow executes.",
  "Inspect the results and resolve pending approvals.",
];

function Mark() {
  return <Image className={styles.mark} src="/airflow-mark.svg" alt="" width={42} height={39} unoptimized />;
}

function Brand() {
  return <Link href="/" className={styles.brand} aria-label="AirFlow home"><Mark /><span>AirFlow</span></Link>;
}

export function Landing() {
  const story = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [chapter, setChapter] = useState(0);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0;
    const update = () => {
      frame = 0;
      if (!story.current || !stage.current) return;
      const range = story.current.offsetHeight - stage.current.offsetHeight;
      const header = parseFloat(getComputedStyle(story.current).getPropertyValue("--header-height")) || 76;
      const progress = reduced.matches || range <= 0 ? 0 : Math.max(0, Math.min(1, (header - story.current.getBoundingClientRect().top) / range));
      const element = stage.current;
      for (let i = 1; i <= 3; i++) element.style.setProperty(`--layer-${i}`, `${i * progress * 15}px`);
      element.style.setProperty("--pulse-x", `${299.8 + progress * 246.4}px`);
      element.style.setProperty("--pulse-y", `${216.86 - progress * 76.72}px`);
      setChapter(progress < .32 ? 0 : progress < .68 ? 1 : 2);
    };
    const schedule = () => { if (!frame) frame = window.requestAnimationFrame(update); };
    update();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    reduced.addEventListener("change", schedule);
    return () => {
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      reduced.removeEventListener("change", schedule);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, []);

  return <div className={styles.page}>
    <a className={styles.skip} href="#main-content">Skip to content</a>
    <header className={styles.header}>
      <Brand />
      <nav className={styles.navigation} aria-label="Main navigation">
        <Link href="#overview">Overview</Link>
        <Link href="#how-it-works">How it works</Link>
      </nav>
      <div className={styles.headerActions}>
        <Link className={styles.openLink} href="/workspace">Open workspace</Link>
        <Link className={styles.primary} href="/workspace?new=workspace">Get started <span aria-hidden="true">↗</span></Link>
      </div>
    </header>
    <main id="main-content">
      <section className={styles.story} ref={story} id="overview" aria-label="AirFlow platform overview">
        <div className={styles.stage} ref={stage}>
          <div className={styles.grid} aria-hidden="true" />
          <div className={styles.copy}>
            <div className={styles.eyebrow}><span />Agent execution platform</div>
            <h1 className={styles.headline}>Workflows,<br /><em>in motion.</em></h1>
            <p>Design, run, and review agent workflows in one clear workspace.</p>
            <div className={styles.heroActions}>
              <Link className={styles.primary} href="/workspace">Explore workspace <span aria-hidden="true">↗</span></Link>
              <Link className={styles.textLink} href="#how-it-works">See how it works <span aria-hidden="true">↓</span></Link>
            </div>
          </div>
          <div className={styles.diagram}><Artwork /></div>
          <div className={styles.caption}>
            <strong>0{chapter + 1} / {chapters[chapter]}</strong>
            <span>{chapterDescriptions[chapter]}</span>
          </div>
          <div className={styles.heroFooter}>
            <div className={styles.index}><i />Platform overview</div>
            <div className={styles.progress} aria-label={`Chapter ${chapter + 1} of 3: ${chapters[chapter]}`}>
              <span>0{chapter + 1}</span><span className={styles.track} aria-hidden="true"><i style={{ width: `${(chapter + 1) * 100 / 3}%` }} /></span><span>03</span>
            </div>
            <button className={styles.scrollHint} onClick={() => window.scrollBy({
              top: window.innerHeight * .65,
              behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
            })}>Scroll to explore <span aria-hidden="true">↓</span></button>
          </div>
        </div>
      </section>
      <Walkthrough />
    </main>
    <footer className={styles.footer}><Brand /><span>Agent execution platform</span></footer>
  </div>;
}
