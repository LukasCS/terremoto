// Draws quakes.json (written by the Lambda function) on a plain SVG map. No libraries,
// no tile server: the outline is Natural Earth 1:50m (public domain) in outline.json.
(async function () {
  const W = -80, E = -60, N = -16, S = -57;
  const k = Math.cos((35 * Math.PI) / 180); // squash longitude at about 35 degrees south
  const px = (lon) => (lon - W) * k;
  const py = (lat) => N - lat;
  const svg = document.getElementById("map");
  svg.setAttribute("viewBox", `0 0 ${((E - W) * k).toFixed(2)} ${N - S}`);
  svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
  const NS = "http://www.w3.org/2000/svg";
  const el = (name, attrs) => { const e = document.createElementNS(NS, name); for (const a in attrs) e.setAttribute(a, attrs[a]); return e; };

  const [outline, data] = await Promise.all([
    fetch("outline.json").then((r) => r.json()),
    fetch("quakes.json", { cache: "no-store" }).then((r) => r.json()),
  ]);

  for (const f of outline.features) {
    let d = "";
    for (const poly of f.geometry.coordinates)
      for (const ring of poly)
        d += "M" + ring.map(([lon, lat]) => `${px(lon).toFixed(2)},${py(lat).toFixed(2)}`).join("L") + "Z";
    svg.appendChild(el("path", { d, class: "country" + (f.properties.name === "Chile" ? " chile" : "") }));
  }
  for (const [name, lon, lat] of [["Arica", -70.3, -18.48], ["Iquique", -70.15, -20.21], ["Antofagasta", -70.4, -23.65],
    ["La Serena", -71.25, -29.9], ["Santiago", -70.65, -33.45], ["Concepción", -73.05, -36.82], ["Puerto Montt", -72.94, -41.47], ["Punta Arenas", -70.91, -53.16]]) {
    svg.appendChild(el("circle", { cx: px(lon), cy: py(lat), r: 0.12, fill: "#cfe0ee" }));
    const t = el("text", { x: px(lon) - 0.3, y: py(lat) + 0.3, class: "label", "text-anchor": "end" }); t.textContent = name; svg.appendChild(t);
  }

  const depthClass = (d) => (d < 70 ? "shallow" : d <= 150 ? "mid" : "deep");
  const fmtTime = (iso) => new Date(iso).toLocaleString("es-CL", { timeZone: "America/Santiago", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const dots = new Map();
  const quakes = [...data.quakes].sort((a, b) => b.mag - a.mag);
  for (const q of quakes) {
    const r = 0.18 * Math.pow(1.9, q.mag - 4);
    const g = el("g", {});
    if (q.summary) g.appendChild(el("circle", { cx: px(q.lon), cy: py(q.lat), r: r + 0.22, class: "alert" }));
    const c = el("circle", { cx: px(q.lon), cy: py(q.lat), r, class: "q " + depthClass(q.depth_km) });
    const title = el("title", {}); title.textContent = `M${q.mag} ${q.place}`; c.appendChild(title);
    c.addEventListener("click", () => select(q.id, true));
    g.appendChild(c); svg.appendChild(g); dots.set(q.id, c);
  }

  const list = document.getElementById("list");
  const onlyChile = document.getElementById("only-chile");
  const minMag = document.getElementById("min-mag");
  function render() {
    list.innerHTML = "";
    const min = parseFloat(minMag.value);
    for (const q of data.quakes) {
      const show = q.mag >= min && (!onlyChile.checked || q.in_chile);
      dots.get(q.id).style.display = show ? "" : "none";
      if (!show) continue;
      const li = document.createElement("li"); li.dataset.id = q.id;
      li.innerHTML = `<div class="top"><span class="mag">${q.mag.toFixed(1)}</span><span class="place"></span>` +
        `${q.level ? `<span class="lvl ${q.level}">${q.level}</span>` : ""}<span class="when">${fmtTime(q.time)}</span></div>` +
        (q.summary ? `<p class="summary"></p>` : "");
      li.querySelector(".place").textContent = q.place;
      if (q.summary) li.querySelector(".summary").textContent = q.summary;
      li.addEventListener("click", () => select(q.id, false));
      list.appendChild(li);
    }
  }
  function select(id, scroll) {
    for (const [qid, c] of dots) c.classList.toggle("sel", qid === id);
    for (const li of list.children) li.classList.toggle("sel", li.dataset.id === id);
    if (scroll) list.querySelector(`[data-id="${id}"]`)?.scrollIntoView({ block: "center" });
  }
  onlyChile.addEventListener("change", render);
  minMag.addEventListener("change", render);
  render();

  const inChile = data.quakes.filter((q) => q.in_chile).length;
  const alerts = data.quakes.filter((q) => q.summary).length;
  document.getElementById("meta").textContent =
    `${data.count} sismos M4.5+ en la zona, ${inChile} en Chile, ${alerts} con resumen · generado ${fmtTime(data.generated_at)} · resumen: ${data.summarizer}`;
  document.getElementById("foot").textContent = window.TERREMOTO_NOTE ||
    `Fuente: ${data.feed.startsWith("s3://") ? "muestra grabada del USGS servida desde S3" : data.feed}. Mapa: Natural Earth (dominio público).`;
})();
