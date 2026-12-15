const COLORES = [
  "#38bdf8", "#f472b6", "#34d399", "#fbbf24",
  "#a78bfa", "#fb7185", "#2dd4bf", "#fb923c"
];
const MIDI_MIN = 21;
const MIDI_MAX = 108;
const MARGEN_X = 16;
const PX_TIEMPO = 36;
const PX_FILA = 8;

let ultimoResultado = null;
let audioCtx = null;
let nodosActivos = [];
let timersTeclas = [];

function esTeclaNegraMidi(midi) {
  return [1, 3, 6, 8, 10].includes(midi % 12);
}

function construirTeclado88() {
  const cont = document.getElementById("teclado");
  cont.innerHTML = "";
  const anchoBlanca = 20;
  const anchoNegra = 12;
  let idxBlanca = 0;
  const posicionesBlancas = {};

  for (let m = MIDI_MIN; m <= MIDI_MAX; m++) {
    if (!esTeclaNegraMidi(m)) {
      const left = idxBlanca * anchoBlanca;
      posicionesBlancas[m] = left;
      const tecla = document.createElement("div");
      tecla.className = "tecla-blanca";
      tecla.dataset.midi = m;
      tecla.style.left = `${left}px`;
      tecla.title = `MIDI ${m}`;
      cont.appendChild(tecla);
      idxBlanca++;
    }
  }

  for (let m = MIDI_MIN; m <= MIDI_MAX; m++) {
    if (esTeclaNegraMidi(m)) {
      const leftBlancaAnterior = posicionesBlancas[m - 1] ?? 0;
      const left = leftBlancaAnterior + anchoBlanca - (anchoNegra / 2);
      const tecla = document.createElement("div");
      tecla.className = "tecla-negra";
      tecla.dataset.midi = m;
      tecla.style.left = `${left}px`;
      tecla.title = `MIDI ${m}`;
      cont.appendChild(tecla);
    }
  }

  cont.style.width = `${idxBlanca * anchoBlanca}px`;
}

function resaltarTecla(midi, activa) {
  const el = document.querySelector(`#teclado [data-midi="${midi}"]`);
  if (!el) return;
  if (activa) el.classList.add("activa");
  else el.classList.remove("activa");
}

function limpiarTeclasActivas() {
  document.querySelectorAll("#teclado .activa").forEach(el => el.classList.remove("activa"));
}

function dibujarRollo(canales) {
  const svg = document.getElementById("rollo");
  const leyenda = document.getElementById("leyenda-canales");
  svg.innerHTML = "";
  leyenda.innerHTML = "";

  const eventos = [];
  let maxFin = 8;
  let minMidi = 48;
  let maxMidi = 84;

  (canales || []).forEach(c => {
    const color = COLORES[(c.canal - 1) % COLORES.length];
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.innerHTML = `<span class="swatch" style="background:${color}"></span>Canal ${c.canal} (${c.clave || "sol"})`;
    leyenda.appendChild(chip);

    (c.eventos || []).forEach(e => {
      const midi = e.midi;
      const inicio = Number(e.inicio) || 0;
      const dur = Number(e.dur) || 1;
      eventos.push({ canal: c.canal, midi, inicio, dur, color });
      if (inicio + dur > maxFin) maxFin = inicio + dur;
      if (midi < minMidi) minMidi = midi;
      if (midi > maxMidi) maxMidi = midi;
    });
  });

  minMidi = Math.max(MIDI_MIN, minMidi - 2);
  maxMidi = Math.min(MIDI_MAX, maxMidi + 2);
  const filas = Math.max(12, maxMidi - minMidi + 1);
  const alto = filas * PX_FILA + 20;
  const ancho = Math.max(760, MARGEN_X * 2 + maxFin * PX_TIEMPO + 40);

  svg.setAttribute("width", ancho);
  svg.setAttribute("height", alto);
  svg.setAttribute("viewBox", `0 0 ${ancho} ${alto}`);

  for (let f = 0; f <= filas; f++) {
    const y = 10 + f * PX_FILA;
    const linea = document.createElementNS("http://www.w3.org/2000/svg", "line");
    linea.setAttribute("x1", MARGEN_X);
    linea.setAttribute("y1", y);
    linea.setAttribute("x2", ancho - MARGEN_X);
    linea.setAttribute("y2", y);
    linea.setAttribute("stroke", "#1e293b");
    linea.setAttribute("stroke-width", "1");
    svg.appendChild(linea);
  }

  eventos.forEach(ev => {
    const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    const x = MARGEN_X + ev.inicio * PX_TIEMPO;
    const y = 10 + (maxMidi - ev.midi) * PX_FILA;
    const w = Math.max(4, ev.dur * PX_TIEMPO - 2);
    const h = Math.max(4, PX_FILA - 2);
    rect.setAttribute("x", x);
    rect.setAttribute("y", y);
    rect.setAttribute("width", w);
    rect.setAttribute("height", h);
    rect.setAttribute("rx", "2");
    rect.setAttribute("fill", ev.color);
    rect.setAttribute("stroke", "#0f172a");
    rect.setAttribute("stroke-width", "1");
    svg.appendChild(rect);
  });
}

function detener() {
  timersTeclas.forEach(id => clearTimeout(id));
  timersTeclas = [];
  nodosActivos.forEach(osc => {
    try { osc.stop(); } catch (_) {}
  });
  nodosActivos = [];
  limpiarTeclasActivas();
}

function reproducir() {
  if (!ultimoResultado || !ultimoResultado.canales || !ultimoResultado.canales.length) {
    return;
  }
  detener();

  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!audioCtx) {
    audioCtx = new AudioContextClass();
  }
  if (audioCtx.state === "suspended") {
    audioCtx.resume();
  }

  const tempo = Number(ultimoResultado.tempo) || 120;
  const segPorTiempo = 60 / tempo;
  const baseTime = audioCtx.currentTime + 0.05;
  const frecuencia = (midi) => 440 * Math.pow(2, (midi - 69) / 12);

  ultimoResultado.canales.forEach(c => {
    (c.eventos || []).forEach(e => {
      const ini = baseTime + (Number(e.inicio) || 0) * segPorTiempo;
      const dur = Math.max(0.05, (Number(e.dur) || 1) * segPorTiempo);

      const osc = audioCtx.createOscillator();
      const g = audioCtx.createGain();
      osc.type = "triangle";
      osc.frequency.value = frecuencia(e.midi);

      g.gain.setValueAtTime(0.0001, ini);
      g.gain.exponentialRampToValueAtTime(0.35, ini + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0001, ini + dur);

      osc.connect(g);
      g.connect(audioCtx.destination);
      osc.start(ini);
      osc.stop(ini + dur + 0.05);
      nodosActivos.push(osc);

      const delayOn = Math.max(0, (ini - audioCtx.currentTime) * 1000);
      const delayOff = Math.max(0, (ini + dur - audioCtx.currentTime) * 1000);
      timersTeclas.push(setTimeout(() => resaltarTecla(e.midi, true), delayOn));
      timersTeclas.push(setTimeout(() => resaltarTecla(e.midi, false), delayOff));
    });
  });
}

function descargarMidi() {
  if (!ultimoResultado || !ultimoResultado.midi_b64) return;
  const binStr = atob(ultimoResultado.midi_b64);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i++) {
    bytes[i] = binStr.charCodeAt(i);
  }
  const blob = new Blob([bytes], { type: "audio/midi" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "bazilio.mid";
  a.click();
  URL.revokeObjectURL(url);
}

function descargarLy() {
  if (!ultimoResultado || !ultimoResultado.lilypond) return;
  const blob = new Blob([ultimoResultado.lilypond], { type: "text/x-lilypond;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "bazilio.ly";
  a.click();
  URL.revokeObjectURL(url);
}

async function ejecutarPrograma() {
  detener();
  const codigo = document.getElementById("codigo").value;
  const entrada = document.getElementById("entrada").value;
  const estado = document.getElementById("estado");
  estado.className = "estado";
  estado.textContent = "Ejecutando...";

  const resp = await fetch("/api/ejecutar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ codigo, entrada })
  });
  const data = await resp.json();
  ultimoResultado = data;

  document.getElementById("salida-texto").textContent =
    (data.salida && data.salida.length) ? data.salida.join("\n") : "(Sin salida de texto)";
  document.getElementById("texto-ly").textContent =
    data.lilypond || "(Sin partitura LilyPond)";

  if (data.ok) {
    const totalNotas = (data.canales || []).reduce((acc, c) => acc + (c.eventos ? c.eventos.length : 0), 0);
    estado.className = "estado ok";
    estado.textContent = `OK — Tempo: ${data.tempo} | Canales activos: ${(data.canales || []).length} | Notas: ${totalNotas}`;
    dibujarRollo(data.canales || []);
  } else {
    estado.className = "estado err";
    estado.textContent = `Error: ${data.error || "Error al ejecutar el programa."}`;
    dibujarRollo([]);
  }
}

async function cargarEjemplos() {
  const sel = document.getElementById("selector-ejemplos");
  try {
    const resp = await fetch("/api/ejemplos");
    const ejemplos = await resp.json();
    ejemplos.forEach((ej, idx) => {
      const opt = document.createElement("option");
      opt.value = String(idx);
      opt.textContent = ej.nombre;
      sel.appendChild(opt);
    });
    sel.addEventListener("change", () => {
      const idx = Number(sel.value);
      if (!Number.isNaN(idx) && ejemplos[idx]) {
        document.getElementById("codigo").value = ejemplos[idx].codigo;
      }
    });
  } catch (e) {
    console.error("No se pudieron cargar los ejemplos:", e);
  }
}

construirTeclado88();
cargarEjemplos();