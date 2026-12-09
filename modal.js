import { api, searchMetadata, suggestSaga, saveWork, saveSaga } from './api.js';
import { esc, MOODS, STATUS_LABELS, KIND_LABELS, parseDuration } from './utils.js';

const layer = document.getElementById('modalLayer');
let activeWorkId = null;
let currentMetadataResults = [];
let metadataSource = 'manual';
let metadataExternalId = '';
let metadataJellyfinId = '';
let suggestionResults = [];

function showModal(html, narrow = false) {
  layer.innerHTML = `<div class="modal ${narrow ? 'modal-narrow' : ''}" role="dialog" aria-modal="true">${html}</div>`;
  layer.classList.add('open');
  layer.setAttribute('aria-hidden', 'false');
  document.body.style.overflow = 'hidden';
  const first = layer.querySelector('input,select,button');
  first?.focus({ preventScroll: true });
}

export function closeModal() {
  layer.classList.remove('open');
  layer.setAttribute('aria-hidden', 'true');
  layer.innerHTML = '';
  document.body.style.overflow = '';
  activeWorkId = null;
  currentMetadataResults = [];
  suggestionResults = [];
}

function moodInputValue(moods = []) {
  return Array.isArray(moods) ? moods.join(', ') : '';
}

function sagaOptions(sagas, selected = '') {
  return `<option value="">Sin saga</option>${sagas.map(saga => `<option value="${saga.id}" ${String(selected) === String(saga.id) ? 'selected' : ''}>${esc(saga.name)}</option>`).join('')}`;
}

export function openWorkModal(work, sagas = [], settings = { providers: {} }, prefill = null) {
  activeWorkId = work?.id ?? null;
  const data = { ...(work || {}), ...(prefill || {}) };
  metadataSource = data.source || 'manual';
  metadataExternalId = data.external_id || '';
  metadataJellyfinId = data.source === 'jellyfin' ? (data.external_id || '') : (data.jellyfin_item_id || '');
  const ratingOptions = ['<option value="">Sin calificar</option>'];
  for (let rating = 1; rating <= 10; rating += .5) ratingOptions.push(`<option value="${rating.toFixed(1)}" ${Number(data.rating) === rating ? 'selected' : ''}>${rating.toFixed(1)}</option>`);
  const providers = [
    ['anilist', 'AniList', true], ['jikan', 'Jikan', true], ['tmdb', 'TMDB', Boolean(settings.providers?.tmdb)], ['jellyfin', 'Jellyfin local', Boolean(settings.providers?.jellyfin)],
  ];
  const form = `<div class="modal-header"><div><h2>${work ? 'Editar obra' : 'Añadir a mi biblioteca'}</h2><p>Importa datos desde una fuente o completa la ficha manualmente.</p></div><button class="icon-button" type="button" data-action="close-modal" aria-label="Cerrar">✕</button></div>
    <form id="workForm"><div class="modal-body">
      <div class="field"><label>Autocompletar desde una fuente</label><div class="metadata-search"><select class="select" id="metadataProvider">${providers.map(([v,l,available]) => `<option value="${v}" ${!available ? 'disabled' : ''}>${l}${!available ? ' (no configurado)' : ''}</option>`).join('')}</select><input class="input" id="metadataQuery" placeholder="Buscar título…" value="${esc(data.title || '')}"><button type="button" class="button button-secondary button-small" id="metadataSearchButton">Buscar</button></div><div class="helper">AniList y Jikan son públicos. TMDB y Jellyfin aparecen disponibles cuando están configurados en .env. La búsqueda no modifica tu biblioteca hasta guardar.</div><div id="metadataResults" class="metadata-results"></div></div>
      <div class="form-grid">
        <div class="field full"><label for="workTitle">Título *</label><input class="input" id="workTitle" name="title" required maxlength="220" value="${esc(data.title || '')}" placeholder="Nombre de la obra"></div>
        <div class="field"><label for="workOriginalTitle">Título original</label><input class="input" id="workOriginalTitle" name="original_title" value="${esc(data.original_title || '')}"></div>
        <div class="field"><label for="workKind">Formato</label><select class="select" id="workKind" name="kind">${Object.entries(KIND_LABELS).map(([v,l]) => `<option value="${v}" ${(data.kind || 'series') === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
        <div class="field"><label for="workStatus">Estado</label><select class="select" id="workStatus" name="status">${Object.entries(STATUS_LABELS).map(([v,l]) => `<option value="${v}" ${(data.status || 'planned') === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
        <div class="field"><label for="workTotalUnits">Total de unidades / episodios</label><input class="input" type="number" id="workTotalUnits" name="total_units" min="1" max="10000" value="${Number(data.total_units || 1)}" required><span class="helper">Una película, OVA o especial suele aportar 1 unidad.</span></div>
        <div class="field"><label for="workCurrentUnit">Unidad actual</label><input class="input" type="number" id="workCurrentUnit" name="current_unit" min="1" max="10000" value="${Number(data.current_unit || 1)}"></div>
        <div class="field"><label for="workDuration">Duración por unidad (min)</label><input class="input" type="number" id="workDuration" name="unit_duration_minutes" min="0" max="1000" step="0.5" value="${Number(data.unit_duration_minutes ?? 24)}"></div>
        <div class="field"><label for="workPause">Pausa exacta (HH:MM:SS o min)</label><input class="input" id="workPause" name="pause_time" placeholder="00:18:42" value="${esc(data.pause_hms || (data.pause_seconds ? '' : '00:00:00'))}"><span class="helper">Respecto a la unidad actual, no a toda la saga.</span></div>
        <div class="field"><label for="workRating">Calificación</label><select class="select" id="workRating" name="rating">${ratingOptions.join('')}</select></div>
        <div class="field"><label for="workRatingTag">Etiqueta rápida</label><select class="select" id="workRatingTag" name="rating_tag"><option value="">Sin etiqueta</option>${['Obra maestra','Me encantó','Muy buena','Entretenida','No era para mí'].map(tag => `<option value="${tag}" ${data.rating_tag === tag ? 'selected' : ''}>${tag}</option>`).join('')}</select></div>
        <div class="field full"><label for="workSaga">Saga</label><select class="select" id="workSaga" name="saga_id">${sagaOptions(sagas, data.saga_id || '')}</select><div id="sagaSuggestions" class="suggestion-row"></div><span class="helper">La secuencia se ordena con el campo de orden; si lo dejas vacío, se añade al final.</span></div>
        <div class="field"><label for="workOrder">Orden dentro de la saga</label><input class="input" type="number" id="workOrder" name="order_index" min="1" value="${data.order_index || ''}" placeholder="Automático"></div>
        <div class="field"><label for="workGenres">Géneros (separados por coma)</label><input class="input" id="workGenres" name="genres" value="${esc((data.genres || []).join(', '))}" placeholder="Aventura, Fantasía"></div>
        <div class="field full"><label for="workMoods">Moods (separados por coma)</label><input class="input" id="workMoods" name="moods" value="${esc(moodInputValue(data.moods))}" placeholder="Ligero / Confort, Emotivo"><span class="helper">Sugerencias: ${MOODS.map(esc).join(' · ')}</span></div>
        <div class="field full"><label for="workPoster">URL de carátula</label><input class="input" id="workPoster" name="poster_url" value="${esc(data.poster_url || '')}" placeholder="https://…"></div>
        <div class="field full"><label for="workSynopsis">Sinopsis / notas</label><textarea class="textarea" id="workSynopsis" name="synopsis" placeholder="Una breve descripción…">${esc(data.synopsis || '')}</textarea></div>
        <div class="field full"><label class="field-inline"><input type="checkbox" id="workFavorite" ${data.favorite ? 'checked' : ''}> Marcar como favorita</label></div>
      </div>
      <input type="hidden" id="workSource" value="${esc(metadataSource)}"><input type="hidden" id="workExternalId" value="${esc(metadataExternalId)}"><input type="hidden" id="workJellyfinId" value="${esc(metadataJellyfinId)}">
    </div><div class="modal-footer"><button class="button button-ghost" type="button" data-action="close-modal">Cancelar</button><button class="button button-primary" type="submit">${work ? 'Guardar cambios' : 'Añadir a mi biblioteca'}</button></div></form>`;
  showModal(form);
  if (data.title) loadSagaSuggestions(data.title);
}

export function openSagaModal() {
  showModal(`<div class="modal-header"><div><h2>Nueva saga</h2><p>Una sola línea secuencial para todas sus entregas.</p></div><button class="icon-button" data-action="close-modal">✕</button></div><form id="sagaForm"><div class="modal-body"><div class="field"><label for="sagaName">Nombre de la saga *</label><input class="input" id="sagaName" name="name" required maxlength="180" placeholder="Nombre de la franquicia"></div><div class="field"><label for="sagaDescription">Descripción</label><textarea class="textarea" id="sagaDescription" name="description" placeholder="Notas sobre el orden de visionado…"></textarea></div></div><div class="modal-footer"><button class="button button-ghost" type="button" data-action="close-modal">Cancelar</button><button class="button button-primary" type="submit">Crear saga</button></div></form>`, true);
}

async function loadSagaSuggestions(title) {
  const target = document.getElementById('sagaSuggestions');
  if (!target || !title?.trim()) return;
  try {
    suggestionResults = await suggestSaga(title);
    if (!target.isConnected) return;
    if (!suggestionResults.length) {
      target.innerHTML = '<span class="helper">No encontramos una saga con un título parecido.</span>';
      return;
    }
    target.innerHTML = `<span class="helper">¿Unir a una saga existente?</span>${suggestionResults.map(item => `<button type="button" data-saga-suggest="${item.id}">${esc(item.name)} · ${Math.round(item.match * 100)}%</button>`).join('')}`;
  } catch { /* La sugerencia es opcional; la edición manual sigue disponible. */ }
}

export async function doMetadataSearch() {
  const provider = document.getElementById('metadataProvider')?.value;
  const query = document.getElementById('metadataQuery')?.value.trim();
  const resultsBox = document.getElementById('metadataResults');
  const button = document.getElementById('metadataSearchButton');
  if (!query || !resultsBox) return;
  button.disabled = true;
  button.textContent = 'Buscando…';
  resultsBox.innerHTML = '<div class="helper">Consultando la fuente…</div>';
  try {
    const payload = await searchMetadata(provider, query);
    currentMetadataResults = payload.results || [];
    if (!currentMetadataResults.length) {
      resultsBox.innerHTML = '<div class="helper">No se encontraron coincidencias. Puedes completar la ficha manualmente.</div>';
    } else {
      resultsBox.innerHTML = currentMetadataResults.map((item, index) => `<button class="metadata-result" type="button" data-metadata-index="${index}">${item.poster_url ? `<img src="${esc(item.poster_url)}" alt="" onerror="this.style.visibility='hidden'">` : '<div class="poster-thumb poster-placeholder" style="width:43px;height:54px">M</div>'}<span><strong>${esc(item.title)}</strong><small>${esc(KIND_LABELS[item.kind] || item.kind)} · ${item.total_units} unidades · ${esc(item.source)}${item.genres?.length ? ` · ${esc(item.genres.slice(0,2).join(', '))}` : ''}</small></span><span class="mini-badge">Usar</span></button>`).join('');
    }
  } catch (error) {
    resultsBox.innerHTML = `<div class="helper">No se pudo consultar la fuente: ${esc(error.message)}</div>`;
  } finally {
    button.disabled = false;
    button.textContent = 'Buscar';
  }
}

export function chooseMetadataResult(index) {
  const item = currentMetadataResults[Number(index)];
  if (!item) return;
  const set = (id, value) => { const element = document.getElementById(id); if (element && value !== undefined && value !== null) element.value = value; };
  set('workTitle', item.title);
  set('workOriginalTitle', item.original_title || '');
  set('workKind', item.kind || 'series');
  set('workTotalUnits', item.total_units || 1);
  set('workCurrentUnit', item.current_unit || 1);
  set('workDuration', item.unit_duration_minutes ?? 24);
  set('workSynopsis', item.synopsis || '');
  set('workPoster', item.poster_url || '');
  set('workGenres', (item.genres || []).join(', '));
  set('workSource', item.source || 'manual');
  set('workExternalId', item.external_id || '');
  set('workJellyfinId', item.source === 'jellyfin' ? item.external_id : '');
  if (item.pause_seconds) set('workPause', `${Math.floor(item.pause_seconds / 60)}:${String(item.pause_seconds % 60).padStart(2, '0')}`);
  metadataSource = item.source || 'manual';
  metadataExternalId = item.external_id || '';
  metadataJellyfinId = item.source === 'jellyfin' ? item.external_id : '';
  const titleInput = document.getElementById('workTitle');
  titleInput?.dispatchEvent(new Event('change', { bubbles: true }));
  loadSagaSuggestions(item.title);
  document.getElementById('metadataResults').innerHTML = `<div class="helper">Ficha completada desde <strong>${esc(item.source)}</strong>. Puedes editar cualquier campo antes de guardar.</div>`;
}

export async function submitWorkForm(event, onSaved) {
  event.preventDefault();
  const form = event.currentTarget;
  const value = name => form.elements.namedItem(name)?.value ?? '';
  const number = (name, fallback = 0) => value(name) === '' ? fallback : Number(value(name));
  const split = name => value(name).split(',').map(item => item.trim()).filter(Boolean);
  let pauseSeconds;
  try { pauseSeconds = parseDuration(value('pause_time')); }
  catch (error) { window.alert(error.message); return; }
  const sagaRaw = value('saga_id');
  const orderRaw = value('order_index');
  const ratingRaw = value('rating');
  const data = {
    title: value('title').trim(), original_title: value('original_title').trim(),
    kind: value('kind'), status: value('status'), total_units: number('total_units', 1),
    current_unit: number('current_unit', 1), unit_duration_minutes: number('unit_duration_minutes', 24),
    pause_seconds: pauseSeconds, rating: ratingRaw ? Number(ratingRaw) : null,
    rating_tag: value('rating_tag'), synopsis: value('synopsis'), poster_url: value('poster_url'),
    genres: split('genres'), moods: split('moods'), saga_id: sagaRaw ? Number(sagaRaw) : null,
    source: document.getElementById('workSource')?.value || 'manual',
    external_id: document.getElementById('workExternalId')?.value || '',
    jellyfin_item_id: document.getElementById('workJellyfinId')?.value || '',
    favorite: Boolean(document.getElementById('workFavorite')?.checked),
  };
  if (orderRaw) data.order_index = Number(orderRaw);
  const submit = form.querySelector('button[type="submit"]');
  submit.disabled = true; submit.textContent = 'Guardando…';
  try {
    const result = await saveWork(data, activeWorkId);
    closeModal();
    onSaved(result);
  } catch (error) {
    window.alert(`No se pudo guardar: ${error.message}`);
    submit.disabled = false; submit.textContent = activeWorkId ? 'Guardar cambios' : 'Añadir a mi biblioteca';
  }
}

export async function submitSagaForm(event, onSaved) {
  event.preventDefault();
  const form = event.currentTarget;
  const name = form.elements.namedItem('name').value.trim();
  const description = form.elements.namedItem('description').value.trim();
  const submit = form.querySelector('button[type="submit"]');
  submit.disabled = true;
  try {
    const result = await saveSaga({ name, description });
    closeModal();
    onSaved(result);
  } catch (error) {
    window.alert(`No se pudo crear la saga: ${error.message}`);
    submit.disabled = false;
  }
}

export function chooseSagaSuggestion(id) {
  const select = document.getElementById('workSaga');
  if (select) select.value = id;
  const target = document.getElementById('sagaSuggestions');
  if (target) target.innerHTML = '<span class="helper">Saga seleccionada. La entrega se añadirá al final salvo que indiques otro orden.</span>';
}
