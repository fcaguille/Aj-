import { esc, statusPill, poster, formatDuration, progressFor, kindMeta, STATUS_LABELS, KIND_LABELS, emptyState, MOODS } from './utils.js';

function statCard(label, value, hint, icon, tone = '') {
  return `<article class="stat-card ${tone}"><div class="stat-label">${esc(label)}</div><div class="stat-icon">${icon}</div><div class="stat-value">${esc(value)}</div><div class="stat-hint">${esc(hint)}</div></article>`;
}

function workCard(work) {
  const progress = progressFor(work);
  const progressLabel = work.status === 'completed' ? 'Completado' : `Unidad ${work.current_unit} de ${work.total_units}`;
  const saga = work.saga_name ? `<span>⌘ ${esc(work.saga_name)}</span>` : `<span>${esc(KIND_LABELS[work.kind] || 'Obra')}</span>`;
  const rating = work.rating ? `<span class="card-rating">★ ${Number(work.rating).toFixed(1)}</span>` : '';
  const canAdvance = work.status !== 'completed' && (!work.saga_id || work.status === 'watching');
  const advance = canAdvance
    ? `<button class="button button-primary button-small" data-action="advance-work" data-id="${work.id}">＋1</button>`
    : `<button class="button button-ghost button-small" data-action="edit-work" data-id="${work.id}">Editar</button>`;
  return `<article class="work-card">
    <div class="work-cover">${work.poster_url ? `<img src="${esc(work.poster_url)}" alt="Carátula de ${esc(work.title)}" loading="lazy" onerror="this.style.display='none'">` : `<div class="work-cover-placeholder">${esc((work.title || 'M').charAt(0).toUpperCase())}</div>`}<div class="cover-gradient"></div><div class="cover-status">${statusPill(work.status)}</div><button class="favorite-toggle ${work.favorite ? 'active' : ''}" title="Favorito" data-action="toggle-favorite" data-id="${work.id}" aria-label="Alternar favorito">${work.favorite ? '♥' : '♡'}</button></div>
    <div class="work-card-body"><div class="work-title">${esc(work.title)}</div><div class="work-subtitle">${saga}</div>
      <div class="progress-track"><span class="progress-fill" style="width:${progress}%"></span></div>
      <div class="progress-copy"><span>${progressLabel}</span><span>${Math.round(progress)}%</span></div>
      <div class="card-meta-line"><span>${esc(kindMeta(work))}</span>${rating}</div>
      ${work.genres?.length ? `<div class="genre-list">${work.genres.slice(0, 3).map(g => `<span class="genre-chip">${esc(g)}</span>`).join('')}</div>` : ''}
      <div class="card-actions">${advance}<button class="button button-ghost button-small" data-action="edit-work" data-id="${work.id}">Editar</button></div>
    </div>
  </article>`;
}

export function renderDashboard({ stats, works, recommendations }) {
  const watching = works.filter(work => work.status === 'watching').slice(0, 4);
  const recent = recommendations.slice(0, 3);
  const statusRows = [
    ['Viendo', stats.status_counts?.watching || 0, 'state-watching'],
    ['Terminado', stats.status_counts?.completed || 0, 'state-completed'],
    ['Abandonado', stats.status_counts?.dropped || 0, 'state-dropped'],
    ['Planeo ver', stats.status_counts?.planned || 0, 'state-planned'],
  ];
  const max = Math.max(1, ...statusRows.map(row => row[1]));
  return `<div class="page-intro"><div><div class="eyebrow">TU UNIVERSO, A TU RITMO</div><h1>Tu biblioteca, en equilibrio.</h1><p class="subtitle">Un pequeño espacio para seguir las historias que te acompañan.</p></div><button class="button button-primary" data-action="open-add-work">＋ Añadir una obra</button></div>
    <div class="stats-grid">
      ${statCard('Tiempo visto', `${stats.hours_watched ?? 0} h`, 'Tiempo estimado acumulado', '◷', 'peach')}
      ${statCard('En tu biblioteca', stats.total_works ?? 0, `${stats.movies ?? 0} películas · ${stats.series_and_other ?? 0} series y especiales`, '▤')}
      ${statCard('Nota media', stats.average_rating ? Number(stats.average_rating).toFixed(1) : '—', `${stats.rated_count ?? 0} obras calificadas`, '★', 'mauve')}
      ${statCard('Sagas activas', new Set(works.filter(w => w.status === 'watching' && w.saga_id).map(w => w.saga_id)).size, 'Historias con una secuencia en marcha', '⌘', 'teal')}
    </div>
    <div class="dashboard-columns">
      <section><div class="section-heading"><h2>Continúa donde lo dejaste</h2><button class="text-link" data-route="library">Ver biblioteca →</button></div>
        <div class="panel"><div class="continue-list">${watching.length ? watching.map(work => {
          const progress = progressFor(work);
          return `<div class="continue-item">${poster(work.poster_url, work.title)}<div><div class="continue-title">${esc(work.title)}</div><div class="continue-meta">${esc(KIND_LABELS[work.kind] || 'Obra')} · Unidad ${work.current_unit}/${work.total_units}</div><div class="progress-track"><span class="progress-fill" style="width:${progress}%"></span></div><div class="progress-copy"><span>${work.saga_name ? esc(work.saga_name) : 'En curso'}</span><span>${Math.round(progress)}%</span></div></div><button class="button button-primary button-small" data-action="advance-work" data-id="${work.id}">＋1</button></div>`;
        }).join('') : emptyState('◌', 'Todo está tranquilo por aquí', 'Cuando empieces una obra, aparecerá en esta sección.', '<button class="button button-secondary button-small" data-action="open-add-work">Añadir obra</button>')}</div></div>
        <div class="section-heading"><h2>Una sugerencia para ti</h2><button class="text-link" data-route="recommendations">Ver recomendaciones →</button></div>
        <div class="recommend-grid">${recent.length ? recent.map(item => `<article class="recommend-card">${poster(item.poster_url, item.title)}<div class="recommend-content"><h3>${esc(item.title)}</h3><div class="recommend-reason">${esc(item.reasons?.[0] || 'Pendiente en tu biblioteca')}</div><div class="recommend-score">${item.estimated_minutes} min aprox.</div><button class="button button-ghost button-small" data-action="edit-work" data-id="${item.id}">Abrir ficha</button></div></article>`).join('') : emptyState('✦', 'Tu siguiente historia te espera', 'Añade obras a Planeo ver para recibir sugerencias.')}</div>
      </section>
      <aside><div class="section-heading"><h2>Así va tu colección</h2></div><div class="panel"><div class="mini-stat-row">${statusRows.map(([label,count,cls]) => `<div class="state-row"><span>${label}</span><div class="state-bar"><i class="${cls}" style="width:${count / max * 100}%"></i></div><strong>${count}</strong></div>`).join('')}</div>
        <div class="section-heading"><h2>Tu mezcla audiovisual</h2><span class="section-note">Por cantidad</span></div><div class="mini-stat-row"><div class="state-row"><span>Series y otros</span><div class="state-bar"><i style="width:${stats.series_share || 0}%;background:var(--lavender)"></i></div><strong>${stats.series_share || 0}%</strong></div><div class="state-row"><span>Películas</span><div class="state-bar"><i style="width:${stats.movie_share || 0}%;background:var(--peach)"></i></div><strong>${stats.movie_share || 0}%</strong></div></div>
        <div class="quick-actions"><button class="quick-action" data-route="roulette"><span>◉</span><strong>¿Qué veo hoy?</strong><small>Deja que el azar elija.</small></button><button class="quick-action" data-route="sagas"><span>⌘</span><strong>Mis sagas</strong><small>Continúa en orden.</small></button></div>
      </div></aside>
    </div>`;
}

export function renderLibrary(works, filters = {}) {
  const statuses = ['all', 'watching', 'planned', 'completed', 'dropped'];
  const kinds = ['all', 'series', 'season', 'movie', 'ova', 'special'];
  return `<div class="page-intro"><div><div class="eyebrow">CATÁLOGO PERSONAL</div><h1>Mi biblioteca</h1><p class="subtitle">Todo lo que has visto, estás viendo o quieres descubrir.</p></div><button class="button button-primary" data-action="open-add-work">＋ Añadir obra</button></div>
    <div class="toolbar"><div class="search-field"><span>⌕</span><input class="input" id="librarySearch" placeholder="Buscar por título o saga…" value="${esc(filters.q || '')}"></div><select class="select" id="libraryStatus">${statuses.map(status => `<option value="${status}" ${(filters.status || 'all') === status ? 'selected' : ''}>${status === 'all' ? 'Todos los estados' : STATUS_LABELS[status]}</option>`).join('')}</select><select class="select" id="libraryKind">${kinds.map(kind => `<option value="${kind}" ${(filters.kind || 'all') === kind ? 'selected' : ''}>${kind === 'all' ? 'Todos los formatos' : KIND_LABELS[kind]}</option>`).join('')}</select><span class="section-note">${works.length} ${works.length === 1 ? 'obra' : 'obras'}</span></div>
    <div class="works-grid">${works.length ? works.map(workCard).join('') : emptyState('▤', 'No hay resultados', 'Prueba con otro filtro o añade una obra a tu biblioteca.', '<button class="button button-secondary button-small" data-action="open-add-work">Añadir obra</button>')}</div>`;
}

export function renderSagas(sagas) {
  const cards = sagas.map(saga => {
    let runningOffset = 0;
    const entries = saga.entries.map((work, index) => {
      const start = runningOffset + 1;
      const end = runningOffset + Number(work.total_units);
      runningOffset = end;
      const current = work.status === 'watching';
      const range = work.total_units > 1 ? `Unidades ${start}–${end}` : `Unidad ${start}`;
      return `<div class="saga-entry ${current ? 'current' : ''}"><div class="saga-entry-number">${String(index + 1).padStart(2, '0')}</div><div><div class="saga-entry-title">${esc(work.title)}</div><div class="saga-entry-meta">${esc(KIND_LABELS[work.kind] || 'Obra')} · ${work.total_units} ${work.total_units === 1 ? 'unidad' : 'unidades'} · ${formatDuration(work.unit_duration_minutes)} c/u</div></div><span class="saga-range">${range}</span>${statusPill(work.status)}<button class="button button-ghost button-small" data-action="edit-work" data-id="${work.id}">Editar</button></div>`;
    }).join('');
    const progress = Math.min(100, saga.progress_percent || 0);
    const inputValue = saga.current_absolute || 1;
    return `<article class="saga-card"><div class="saga-top"><div class="saga-title-wrap"><div class="eyebrow">LÍNEA SECUENCIAL · ${saga.entries.length} ENTREGAS</div><h2 class="saga-title">${esc(saga.name)}</h2><p class="saga-description">${esc(saga.description || 'Una única secuencia: temporadas, películas, OVAs y especiales.')}</p></div><div class="saga-progress-side"><div class="saga-progress-numbers"><span>Progreso absoluto</span><strong>${Math.max(0, inputValue - 1)} / ${saga.total_units}</strong></div><div class="progress-track"><span class="progress-fill" style="width:${progress}%"></span></div><div class="saga-controls"><input type="number" class="input saga-number" id="saga-position-${saga.id}" min="1" max="${saga.total_units + 1}" value="${inputValue}" aria-label="Unidad absoluta actual"><button class="button button-secondary button-small" data-action="set-saga-position" data-id="${saga.id}">Ir a unidad</button><button class="button button-primary button-small" data-action="advance-saga" data-id="${saga.id}">＋1</button></div><div class="helper">El número representa la unidad que toca ver. ${saga.total_units + 1} termina la saga.</div></div></div><div class="saga-entries">${entries || emptyState('⌘','Saga vacía','Añade entregas para crear su secuencia.')}</div></article>`;
  }).join('');
  return `<div class="page-intro"><div><div class="eyebrow">ORDEN DE VISIONADO</div><h1>Mis sagas</h1><p class="subtitle">Una sola línea para temporadas, especiales, OVAs y películas.</p></div><div class="field-inline"><button class="button button-secondary" data-action="open-add-saga">＋ Nueva saga</button><button class="button button-primary" data-action="open-add-work">＋ Añadir entrega</button></div></div>
    ${sagas.length ? `<div class="saga-stack">${cards}</div>` : emptyState('⌘', 'Todavía no tienes sagas', 'Crea una saga y añade sus entregas en el orden que quieras.', '<button class="button button-primary button-small" data-action="open-add-saga">Crear mi primera saga</button>')}`;
}

export function renderRecommendations(items) {
  const cards = items.map(item => `<article class="recommend-card">${poster(item.poster_url, item.title)}<div class="recommend-content"><h3>${esc(item.title)}</h3><div class="recommend-reason">${esc(item.reasons?.join(' · ') || 'Pendiente en tu biblioteca')}</div><div class="genre-list">${(item.genres || []).slice(0,2).map(g => `<span class="genre-chip">${esc(g)}</span>`).join('')}</div><div class="recommend-score">${item.rating ? `Tu nota: ${Number(item.rating).toFixed(1)} · ` : ''}${item.estimated_minutes} min aprox.</div><button class="button button-ghost button-small" data-action="edit-work" data-id="${item.id}">Ver ficha</button></div></article>`).join('');
  return `<div class="page-intro"><div><div class="eyebrow">DESCUBRIMIENTO SIN PRISA</div><h1>Para ti</h1><p class="subtitle">Sugerencias de tu propia biblioteca, basadas en tus gustos y tus sagas.</p></div></div>
    <div class="inline-note"><strong>Cómo funciona:</strong> se priorizan las siguientes entregas de sagas que ya empezaste y las obras que comparten géneros con tus calificaciones de 8.0 o más. No consulta catálogos externos.</div>
    <div class="recommend-grid">${cards || emptyState('✦', 'Aún no hay sugerencias', 'Añade algunas obras a Planeo ver y puntúa tus favoritas para afinar las recomendaciones.')}</div>`;
}

export function renderRoulette() {
  const moodButtons = ['all', ...MOODS].map((mood, index) => `<button class="mood-option ${index === 0 ? 'selected' : ''}" data-mood="${esc(mood)}">${index === 0 ? 'Cualquier mood' : esc(mood)}</button>`).join('');
  return `<div class="page-intro"><div><div class="eyebrow">ELIGE SIN PENSAR DEMASIADO</div><h1>¿Qué veo hoy?</h1><p class="subtitle">Un pequeño sorteo entre lo que ya tienes guardado.</p></div></div>
    <div class="roulette-layout"><section class="panel roulette-filters"><div class="panel-head"><h2>Afina el sorteo</h2><span class="mini-badge">ALEATORIO</span></div>
      <div class="field"><label>Mood de hoy</label><div class="mood-options" id="moodOptions">${moodButtons}</div></div>
      <div class="field"><label for="rouletteStatus">Estado de la obra</label><select class="select" id="rouletteStatus"><option value="planned">Planeo ver</option><option value="watching">Viendo</option><option value="all">Ambos estados</option></select></div>
      <div class="field"><label>Tiempo disponible</label><div class="range-row"><input type="range" id="rouletteTime" min="0" max="240" step="5" value="0"><span class="range-value" id="rouletteTimeLabel">Sin límite</span></div><div class="field-hint">Se usa la duración de una película o de una unidad/episodio.</div></div>
      <button class="button button-primary" id="drawButton" style="width:100%;margin-top:4px">◉ Sorpréndeme</button>
    </section>
    <section class="roulette-stage" id="rouletteStage"><div class="roulette-orbit">✦</div><h2>Una historia te está esperando</h2><p>Selecciona tu mood y el tiempo que tienes. El sorteo elegirá una obra de tu biblioteca que encaje con esos filtros.</p><span class="mini-badge">TU BIBLIOTECA · TU ELECCIÓN</span></section></div>`;
}

export function renderRouletteResult(payload) {
  const stage = document.getElementById('rouletteStage');
  if (!stage) return;
  if (!payload.result) {
    stage.innerHTML = `<div class="roulette-orbit">◌</div><h2>No hubo coincidencias</h2><p>${esc(payload.message || 'No encontramos obras para esos filtros.')}</p><span class="mini-badge">AJUSTA TUS FILTROS</span>`;
    return;
  }
  const work = payload.result;
  stage.innerHTML = `<div class="roulette-orbit">✦</div><div class="eyebrow">EL SORTEO HA ELEGIDO</div><h2>${esc(work.title)}</h2><p>${esc(work.saga_name || KIND_LABELS[work.kind] || 'De tu biblioteca')} · ${work.suggested_session_minutes} minutos aprox. · ${esc(STATUS_LABELS[work.status])}</p><div class="roulette-result"><div class="recommend-card">${poster(work.poster_url, work.title)}<div class="recommend-content"><h3>${esc(work.title)}</h3><div class="recommend-reason">${esc(work.synopsis || 'Una historia de tu biblioteca, lista para continuar.')}</div><div class="genre-list">${(work.moods || []).map(m => `<span class="genre-chip">${esc(m)}</span>`).join('')}</div><button class="button button-secondary button-small" data-action="edit-work" data-id="${work.id}">Abrir ficha</button></div></div></div><div class="section-note" style="margin-top:16px">${esc(payload.message)} · Puedes volver a sortear cuando quieras.</div>`;
}
