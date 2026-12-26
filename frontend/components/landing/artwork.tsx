import type { CSSProperties } from "react";
import styles from "./landing.module.css";

type Point = [number, number];
const project = (x: number, y: number, z = 0): Point => [98 + 440 * x + 210 * y, 205 - 137 * x + 122 * y + z];
const point = (p: Point) => p.map((n) => n.toFixed(1)).join(",");
const segment = (a: Point, b: Point) => `M${point(a)}L${point(b)}`;
function rounded(x: number, y: number, w: number, h: number, z: number, r = .035) {
  const p = (a: number, b: number) => point(project(a, b, z));
  return `M${p(x+r,y)}L${p(x+w-r,y)}Q${p(x+w,y)} ${p(x+w,y+r)}L${p(x+w,y+h-r)}Q${p(x+w,y+h)} ${p(x+w-r,y+h)}L${p(x+r,y+h)}Q${p(x,y+h)} ${p(x,y+h-r)}L${p(x,y+r)}Q${p(x,y)} ${p(x+r,y)}Z`;
}

function GlassLayer({ index }: { index: number }) {
  const z = index * 85;
  const a = project(.035, 1, z), b = project(.965, 1, z), c = project(1, .965, z), d = project(1, .035, z);
  const lower = (p: Point): Point => [p[0], p[1] + 11];
  return (
    <g className={styles.glassLayer} style={{ "--layer": `var(--layer-${index}, 0px)` } as CSSProperties}>
      <path d={`M${point(a)}L${point(b)}L${point(c)}L${point(d)}L${point(lower(d))}L${point(lower(c))}L${point(lower(b))}L${point(lower(a))}Z`} fill="url(#af-edge)" stroke="#8a8ea6" strokeOpacity=".65" strokeWidth="1.1" />
      <path d={rounded(0, 0, 1, 1, z)} fill={`url(#af-glass-${index})`} stroke={index === 0 ? "#536ed0" : "#6278cf"} strokeOpacity={index === 0 ? .95 : .68} strokeWidth={index === 0 ? 1.9 : 1.3} />
      <path d={rounded(.012, .016, .976, .968, z-1, .03)} fill="none" stroke="#e8f0ff" strokeOpacity=".22" strokeWidth=".8" />
      {Array.from({ length: 27 }, (_, i) => {
        const f = (i + 1) / 28;
        return <path key={i} d={segment(project(.025,f,z-.8),project(.975,f,z-.8)) + segment(project(f,.025,z-.8),project(f,.975,z-.8))} fill="none" stroke="#5873d0" strokeOpacity={(i+1)%4 === 0 ? .28 : .13} strokeWidth=".65" />;
      })}
      <path d={rounded(.006,.006,.988,.988,z-1.5)} fill="url(#af-reflection)" opacity={index === 0 ? .8 : .44} />
      <path d={segment(project(.04,1,z),project(.96,1,z))} stroke="#eaf3ff" strokeOpacity={index === 0 ? .85 : .53} strokeWidth="1.8" />
      {index === 0 ? <>
        <path d={segment(project(.08,.5,z-3),project(.91,.5,z-3))} stroke="#6385ed" strokeWidth="9" opacity=".37" filter="url(#af-glow)" fill="none" />
        <path d={segment(project(.08,.5,z-3),project(.91,.5,z-3))} stroke="#4b63cc" strokeWidth="2.5" fill="none" />
        {[.13, .41, .69].map((x) => {
          const a = project(x,.64,z-4), b = project(x+.18,.64,z-4), c = project(x+.18,.36,z-4);
          const up = (p: Point): Point => [p[0],p[1]-11];
          const center = project(x+.09,.5,z-18);
          return <g key={x}>
            <path d={`M${point(a)}L${point(b)}L${point(c)}L${point(up(c))}L${point(up(b))}L${point(up(a))}Z`} fill="#647cda" fillOpacity=".9" stroke="#5269c9" strokeWidth=".9" />
            <path d={rounded(x,.36,.18,.28,z-15,.028)} fill="url(#af-node)" stroke="#4b63cc" strokeWidth="1.6" />
            <path d={rounded(x+.014,.39,.152,.22,z-16,.022)} fill="none" stroke="#f3f7ff" strokeOpacity=".7" strokeWidth=".9" />
            <circle cx={center[0]} cy={center[1]} r="3" fill="white" filter="url(#af-smallglow)" />
          </g>;
        })}
        {[[.06,.12],[.94,.12],[.06,.88],[.94,.88]].map(([x,y]) => {
          const p = project(x,y,z-3);
          return <g key={`${x}-${y}`}><circle cx={p[0]} cy={p[1]} r="3.4" fill="#405bce" /><circle cx={p[0]} cy={p[1]} r="6.5" fill="none" stroke="#536dce" strokeOpacity=".65" /></g>;
        })}
      </> : Array.from({length: 4}, (_, j) => {
        const y = .19+j*.20, start = project(.08,y,z-3), mid = project(.44,y,z-3), turn = project(.56,y+.07,z-3), end = project(.91,y+.07,z-3);
        return <g key={j}>
          <path d={segment(start,mid)+`L${point(turn)}L${point(end)}`} fill="none" stroke="#4864cc" strokeWidth={j===1?2:1} strokeOpacity={j===1?.8:.48} />
          {[start,end].map((p,i) => <circle key={i} cx={p[0]} cy={p[1]} r="2.8" fill="#4965ce" opacity=".9" />)}
        </g>;
      })}
    </g>
  );
}

export function Artwork() {
  return <svg className={styles.artwork} viewBox="0 0 880 680" aria-hidden="true" focusable="false">
    <defs>
      <linearGradient id="af-edge" x1="0" x2="1" y1="0" y2="1"><stop stopColor="#9db4ff" stopOpacity=".8" /><stop offset=".45" stopColor="#657de1" stopOpacity=".82" /><stop offset="1" stopColor="#5369ca" stopOpacity=".9" /></linearGradient>
      <linearGradient id="af-glass-0" x1="0" x2=".9" y1="0" y2="1"><stop stopColor="#e4eeff" stopOpacity=".85" /><stop offset=".4" stopColor="#a7b8fa" stopOpacity=".7" /><stop offset="1" stopColor="#7892ed" stopOpacity=".66" /></linearGradient>
      <linearGradient id="af-glass-1" x1="0" x2="1" y1="0" y2="1"><stop stopColor="#c8dbff" stopOpacity=".8" /><stop offset=".55" stopColor="#9bacf2" stopOpacity=".7" /><stop offset="1" stopColor="#7890e3" stopOpacity=".72" /></linearGradient>
      <linearGradient id="af-glass-2" x1="0" x2="1" y1="0" y2="1"><stop stopColor="#c9d9ff" stopOpacity=".8" /><stop offset=".5" stopColor="#a2b3f3" stopOpacity=".74" /><stop offset="1" stopColor="#8296e4" stopOpacity=".76" /></linearGradient>
      <linearGradient id="af-glass-3" x1="0" x2="1" y1="0" y2="1"><stop stopColor="#c4d5ff" stopOpacity=".85" /><stop offset=".6" stopColor="#a0b2f6" stopOpacity=".75" /><stop offset="1" stopColor="#788de0" stopOpacity=".78" /></linearGradient>
      <linearGradient id="af-node" x1="0" x2="1" y1="0" y2="1"><stop stopColor="#edf5ff" stopOpacity=".95" /><stop offset="1" stopColor="#8299f0" stopOpacity=".85" /></linearGradient>
      <linearGradient id="af-reflection" x1="0" x2="1" y1=".15" y2=".8"><stop stopColor="#d1d4e1" stopOpacity=".18" /><stop offset=".27" stopColor="#cacedf" stopOpacity=".02" /><stop offset=".39" stopColor="#d8dae3" stopOpacity=".16" /><stop offset=".47" stopColor="#c2c6dd" stopOpacity=".015" /><stop offset=".75" stopColor="#c2c6dd" stopOpacity=".01" /><stop offset="1" stopColor="#405bce" stopOpacity=".1" /></linearGradient>
      <filter id="af-glow" x="-50%" y="-100%" width="200%" height="300%"><feGaussianBlur stdDeviation="5" /></filter>
      <filter id="af-smallglow" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="2.2" result="blur" /><feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
      <radialGradient id="af-halo"><stop stopColor="#9097bd" stopOpacity=".16" /><stop offset="1" stopColor="#9097bd" stopOpacity="0" /></radialGradient>
    </defs>
    <ellipse cx="462" cy="340" rx="398" ry="305" fill="url(#af-halo)" />
    <g opacity=".4" stroke="#888a96" fill="none" strokeWidth=".8" strokeDasharray="3 6">
      {[[.035,.035],[.965,.035],[.035,.965],[.965,.965]].map(([x,y],i) => <path key={i} d={segment(project(x,y,-9),project(x,y,291))} />)}
    </g>
    {[3,2,1,0].map((index) => <GlassLayer key={index} index={index} />)}
    <circle className={styles.flowPulse} r="4.2" fill="white" filter="url(#af-smallglow)" />
    <g fill="#4d6098" fontFamily="Consolas, monospace" fontSize="10" letterSpacing="1.1" opacity=".85">
      <path d="M748 188h22l17-17h49" stroke="#647ac3" strokeWidth="1" fill="none" /><circle cx="748" cy="188" r="2.5" fill="#4c63c7" /><text x="790" y="163">FLOW</text>
      <path d="M750 445h18l15 15h52" stroke="#647ac3" strokeWidth="1" fill="none" /><circle cx="750" cy="445" r="2.5" fill="#4c63c7" /><text x="785" y="476">RUNTIME</text>
    </g>
    <g fill="#52669a" opacity=".7" fontFamily="Consolas, monospace" fontSize="9" letterSpacing="1"><text x="81" y="590">FIG. 01</text><path d="M81 600h43m-43 0v-7m43 7v-7" stroke="#667abe" fill="none" /></g>
  </svg>;
}
