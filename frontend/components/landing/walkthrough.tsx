"use client";

import Link from "next/link";
import { Bot, Flag, Play, Save, ShieldCheck } from "lucide-react";
import { useState } from "react";
import styles from "./landing.module.css";

const phases = [
  { name: "Design the flow", detail: "Configure a provider and agent, then create a workflow with the agent that will handle its input.", focus: [0, 1] },
  { name: "Execute each step", detail: "Start a manual run. The agent receives the input and generates a response for review.", focus: [1] },
  { name: "Review the run", detail: "Review the response at the approval step. An approved run saves its result and finishes.", focus: [2, 3, 4] },
];

const nodes = [
  { name: "Start", icon: Play },
  { name: "Agent", icon: Bot },
  { name: "Approval", icon: ShieldCheck },
  { name: "Save result", icon: Save },
  { name: "End", icon: Flag },
];

export function Walkthrough() {
  const [selected, setSelected] = useState(0);
  const phase = phases[selected];
  return <section className={styles.walkthrough} id="how-it-works" aria-labelledby="walkthrough-title">
    <div className={styles.sectionIntro}>
      <div><div className={styles.eyebrow}><span />How it works</div>
        <h2 id="walkthrough-title">From setup to review.</h2></div>
      <p>Explore the stages of a workflow in the AirFlow workspace.</p>
    </div>
    <div className={styles.walkthroughLayout}>
      <div className={styles.phaseSelectors} role="group" aria-label="Walkthrough stages">
        {phases.map((item, index) => <button key={item.name} type="button"
          className={styles.phaseButton} aria-pressed={selected === index} aria-controls="workflow-walkthrough-panel"
          onClick={() => setSelected(index)}>
          <span className={styles.stepNumber}>0{index + 1}</span>
          <strong>{item.name}</strong><span aria-hidden="true" className={styles.phaseArrow}>→</span>
        </button>)}
      </div>
      <div className={styles.blueprint} id="workflow-walkthrough-panel">
        <div className={styles.blueprintHeading}><strong>Workflow blueprint</strong><span>Fixed sequence</span></div>
        <ol className={styles.nodeTrack} aria-label="Workflow sequence">
          {nodes.map(({ name, icon: Icon }, index) => <li key={name} className={styles.blueprintNode}
            data-active={phase.focus.includes(index)}>
            <span className={styles.nodeIcon}><Icon size={20} strokeWidth={1.8} aria-hidden="true" /></span>
            <strong>{name}</strong>
            {index < nodes.length - 1 && <span className={styles.nodeArrow} aria-hidden="true">→</span>}
          </li>)}
        </ol>
        <div className={styles.phaseDetail} aria-live="polite" aria-atomic="true">
          <strong>{phase.name}</strong><p>{phase.detail}</p>
        </div>
      </div>
    </div>
    <Link className={styles.primary} href="/workspace">Open workspace <span aria-hidden="true">↗</span></Link>
  </section>;
}
