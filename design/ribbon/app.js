(() => {
  "use strict";

  const icons = ["search", "write", "check"];
  const steps = [
    { name: "Research", type: "Agent", detail: "Collect sources and organize the findings for the weekly brief." },
    { name: "Write", type: "Agent", detail: "Turn the research findings into a structured draft." },
    { name: "Approval", type: "Human review", detail: "Review the draft and approve the completed brief." }
  ];
  const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const svgNS = "http://www.w3.org/2000/svg";

  // Project a twisting ribbon of streamlines through a gently curving axis.
  // Catmull–Rom interpolation keeps the individual strokes smooth at any size.
  const field = document.getElementById("line-field");
  const pathFor = u => {
    const points = [];
    for (let i = 0; i <= 36; i++) {
      const t = i / 36;
      const turn = .12 + 5.8 * t;
      const axis = 170 + 56 * Math.sin(2 * Math.PI * t - .45) + 14 * Math.cos(4 * Math.PI * t);
      const radius = 110 + 27 * Math.cos(2 * Math.PI * t + .7);
      const depth = 68 * Math.sin(Math.PI * t) ** 2;
      const bow = 24 * (1 - u * u) * Math.sin(2 * Math.PI * t + .4);
      points.push([-90 + 1620 * t + depth * u * Math.sin(turn), axis + radius * u * Math.cos(turn) + bow]);
    }
    let d = `M${points[0][0].toFixed(1)} ${points[0][1].toFixed(1)}`;
    for (let i = 0; i < points.length - 1; i++) {
      const p0 = points[Math.max(0, i - 1)], p1 = points[i];
      const p2 = points[i + 1], p3 = points[Math.min(points.length - 1, i + 2)];
      const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
      const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
      d += ` C${c1[0].toFixed(1)} ${c1[1].toFixed(1)} ${c2[0].toFixed(1)} ${c2[1].toFixed(1)} ${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`;
    }
    return d;
  };
  const strokes = document.createDocumentFragment();
  for (let i = 0; i < 188; i++) {
    const path = document.createElementNS(svgNS, "path");
    path.setAttribute("d", pathFor(2 * i / 187 - 1));
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "url(#line-ink)");
    path.setAttribute("stroke-width", i % 9 === 0 ? ".95" : ".62");
    path.setAttribute("vector-effect", "non-scaling-stroke");
    strokes.appendChild(path);
  }
  field.appendChild(strokes);

  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  let pending = false;
  const updateFlow = () => {
    pending = false;
    if (reduced.matches) return;
    const progress = Math.min(1, Math.max(0, window.scrollY / 600));
    field.setAttribute("transform", `translate(${(progress * 14).toFixed(1)} 0)`);
  };
  window.addEventListener("scroll", () => {
    if (!pending && !reduced.matches) {
      pending = true;
      window.requestAnimationFrame(updateFlow);
    }
  }, { passive: true });
  reduced.addEventListener("change", () => {
    if (reduced.matches) field.removeAttribute("transform");
  });

  const landing = document.getElementById("landing");
  const app = document.getElementById("app-view");
  const content = document.getElementById("app-content");
  const dialog = document.getElementById("auth-dialog");
  let selected = 0;
  let approved = false;
  let current = "";
  const status = () => `<span class="status${approved ? " approved" : ""}">${approved ? "Approved" : "Awaiting approval"}</span>`;
  const heading = (kicker, title, description, action = "") => `
    <div class="app-heading"><div><div class="kicker">${kicker}</div><h1>${title}</h1>
    <p class="app-description">${description}</p></div>${action}</div>`;
  const action = (href, label) => `<a class="primary" href="#${href}">${label} ${icon("arrow")}</a>`;
  const rowIcon = name => `<span class="row-icon">${icon(name)}</span>`;

  function workspace() {
    content.innerHTML = heading("Workspace / Overview", "Workspace", "Your workflows and recent runs, together in one place.") + `
      <div class="workspace-grid">
        <section class="panel"><div class="panel-title"><h2>Workflows</h2><span>1 workflow</span></div>
          <div class="workspace-feature"><div class="row-main">${rowIcon("flow")}<div><strong>Weekly research brief</strong><small>3 steps · Workflow canvas</small></div></div>
          <div class="mini-flow" aria-label="Research, Write, Approval">
            ${steps.map((step, index) => `${index ? '<span class="mini-line">→</span>' : ""}<span class="mini-step">${icon(icons[index])}${step.name}</span>`).join("")}
          </div></div>
          <div class="workspace-footer"><a class="row-link" href="#workflow">Open canvas ↗</a></div></section>
        <section class="panel"><div class="panel-title"><h2>Recent run</h2><span>#1042</span></div>
          <div class="workspace-feature"><div class="row-main">${rowIcon("clock")}<div><strong>Run #1042</strong><small>Weekly research brief</small></div></div>
          <div class="workspace-status">${status()}</div>
          <div class="workspace-metrics"><div><small>Duration</small><strong>12.4 s</strong></div><div><small>Tokens</small><strong>3,840</strong></div></div></div>
          <div class="workspace-footer"><a class="row-link" href="#run">Inspect run ↗</a></div></section>
      </div>`;
  }

  function workflow() {
    const nodes = steps.map((step, index) => `${index ? '<span class="connector" aria-hidden="true"></span>' : ""}
      <button class="canvas-node${index === selected ? " selected" : ""}" data-select="${index}" aria-pressed="${index === selected}">
        ${icon(icons[index])}<small>0${index + 1} / ${step.type}</small><strong>${step.name}</strong>
      </button>`).join("");
    content.innerHTML = heading("Workspace / Workflow canvas", "Weekly research brief", "Select a step to inspect its role in the workflow.", action("run", "Inspect run")) + `
      <section class="panel"><div class="panel-title"><h2>Workflow canvas</h2><span>3 steps</span></div>
        <div class="canvas"><div class="canvas-nodes">${nodes}</div></div>
        <div class="inspector"><div class="kicker">Step 0${selected + 1} / ${steps[selected].type}</div>
          <h2>${steps[selected].name}</h2><p>${steps[selected].detail}</p></div>
      </section>`;
    content.querySelectorAll("[data-select]").forEach(button => button.addEventListener("click", () => {
      selected = Number(button.dataset.select);
      workflow();
      content.querySelector(`[data-select="${selected}"]`).focus();
    }));
  }

  function run() {
    const timeline = steps.map((step, index) => `<div class="timeline-item">${rowIcon(icons[index])}
      <div><strong>${step.name}</strong><small>${index < 2 ? "Completed" : approved ? "Approved" : "Awaiting approval"}</small></div></div>`).join("");
    content.innerHTML = heading("Workspace / Run inspector", "Run #1042", "Weekly research brief", '<a class="primary" href="#workflow">View canvas ' + icon("arrow") + "</a>") + `
      <div class="run-layout">
        <section class="panel"><div class="panel-title"><h2>Execution timeline</h2>${status()}</div><div class="timeline">${timeline}</div></section>
        <section class="panel"><div class="panel-title"><h2>Run details</h2></div>
          <div class="metric-list">
            <div class="metric"><span>Duration</span><strong>12.4 s</strong></div>
            <div class="metric"><span>Tokens</span><strong>3,840</strong></div>
            <div class="metric"><span>Workflow</span><strong>Weekly research brief</strong></div>
          </div>
          <div class="panel-actions"><button class="primary" id="approve-run">${approved ? "Reset preview" : "Approve in preview"}</button></div>
        </section>
      </div>`;
    document.getElementById("approve-run").addEventListener("click", () => {
      approved = !approved;
      run();
      document.getElementById("approve-run").focus();
    });
  }

  function render() {
    const route = ["home", "workspace", "workflow", "run"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "home";
    const isHome = route === "home";
    landing.hidden = !isHome;
    app.hidden = isHome;
    document.querySelectorAll("[data-nav]").forEach(link => {
      if (link.dataset.nav === route) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    document.querySelectorAll("[data-app-nav]").forEach(link => {
      link.classList.toggle("active", link.dataset.appNav === route);
      if (link.dataset.appNav === route) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    if (route === "workspace") workspace();
    if (route === "workflow") workflow();
    if (route === "run") run();
    if (current !== route) window.scrollTo({ top: 0, behavior: "instant" });
    current = route;
    document.title = isHome ? "AirFlow — Agent work in full flow" : `AirFlow — ${route === "run" ? "Run #1042" : route[0].toUpperCase() + route.slice(1)}`;
  }
  document.querySelectorAll("[data-step]").forEach(link => link.addEventListener("click", () => {
    selected = Number(link.dataset.step);
  }));
  document.querySelectorAll("[data-auth]").forEach(button => button.addEventListener("click", () => {
    document.getElementById("dialog-title").textContent = button.dataset.auth === "login" ? "Log in" : "Sign up";
    dialog.showModal();
  }));
  dialog.querySelector(".close-dialog").addEventListener("click", () => dialog.close());
  dialog.querySelector("a").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", event => {
    if (event.target === dialog) {
      const rect = dialog.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
    }
  });
  window.addEventListener("hashchange", render);
  render();
})();
