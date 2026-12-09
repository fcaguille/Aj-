export const STATUS_LABELS = {
  watching: 'Viendo', completed: 'Terminado', dropped: 'Abandonado', planned: 'Planeo ver'
};
export const KIND_LABELS = {
  series: 'Serie', season: 'Temporada', movie: 'Película', ova: 'OVA', special: 'Especial'
};
export const MOODS = [
  'Ligero / Confort', 'Adrenalina / Acción', 'Misterio / Cerebral', 'Emotivo', 'Maratón corto', 'Aventura', 'Comedia', 'Oscuro / Intenso'
];

export function esc(value = '') {
  return String(value ?? '').replace(/[&<>"']/g, character => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[character]);
}

export function statusPill(status) {
  return `<span class="status-pill ${esc(status)}">${esc(STATUS_LABELS[status] || status)}</span>`;
}

export function poster(url, title, extraClass = '') {
  const initial = esc((title || 'M').trim().charAt(0).toUpperCase());
  if (url) return `<img class="poster-thumb ${extraClass}" src="${esc(url)}" alt="Carátula de ${esc(title)}" loading="lazy" onerror="this.outerHTML='<div class=&quot;poster-thumb poster-placeholder ${extraClass}&quot;>${initial}</div>'">`;
  return `<div class="poster-thumb poster-placeholder ${extraClass}">${initial}</div>`;
}

export function formatDuration(minutes = 0) {
  const total = Math.max(0, Math.round(Number(minutes) || 0));
  if (total >= 60) return `${Math.floor(total / 60)} h ${total % 60 ? `${total % 60} min` : ''}`.trim();
  return `${total} min`;
}

export function parseDuration(value) {
  const input = String(value ?? '').trim();
  if (!input) return 0;
  if (/^\d+(?:\.\d+)?$/.test(input)) return Math.round(Number(input) * 60);
  const parts = input.split(':').map(Number);
  if (parts.some(part => !Number.isInteger(part) || part < 0) || ![2, 3].includes(parts.length)) throw new Error('Usa HH:MM:SS, MM:SS o minutos.');
  let seconds;
  if (parts.length === 2) {
    if (parts[1] > 59) throw new Error('Los segundos deben ser menores a 60.');
    seconds = parts[0] * 60 + parts[1];
  } else {
    if (parts[1] > 59 || parts[2] > 59) throw new Error('Minutos y segundos deben ser menores a 60.');
    seconds = parts[0] * 3600 + parts[1] * 60 + parts[2];
  }
  return seconds;
}

export function formatHms(seconds = 0) {
  const value = Math.max(0, Math.floor(Number(seconds) || 0));
  const h = String(Math.floor(value / 3600)).padStart(2, '0');
  const m = String(Math.floor((value % 3600) / 60)).padStart(2, '0');
  const s = String(value % 60).padStart(2, '0');
  return `${h}:${m}:${s}`;
}

export function todayLabel() {
  return new Intl.DateTimeFormat('es-MX', { weekday: 'short', day: 'numeric', month: 'short' }).format(new Date());
}

export function progressFor(work) {
  if (work.status === 'completed') return 100;
  if (work.progress_percent !== undefined && work.progress_percent !== null) return Math.min(99, Math.max(0, Number(work.progress_percent)));
  const completedBeforeCurrent = Math.max(0, (Number(work.current_unit || 1) - 1) / Math.max(1, Number(work.total_units || 1)));
  return Math.min(99, Math.max(0, completedBeforeCurrent * 100));
}

export function emptyState(icon, title, copy, button = '') {
  return `<div class="empty-state"><div class="empty-illustration">${icon}</div><h3>${esc(title)}</h3><p>${esc(copy)}</p>${button}</div>`;
}

export function kindMeta(work) {
  const kind = KIND_LABELS[work.kind] || 'Obra';
  if (work.kind === 'movie') return `${kind} · ${formatDuration(work.unit_duration_minutes)}`;
  return `${kind} · ${work.total_units} ${work.total_units === 1 ? 'unidad' : 'unidades'} · ${formatDuration(work.unit_duration_minutes)} c/u`;
}
