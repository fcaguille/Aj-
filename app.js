import {
  api, getWorks, getSagas, getStats, getRecommendations, getSettings,
  getWork, advanceWork, advanceSaga, setSagaPosition, removeWork, deleteSaga,
  getRoulettePick, saveWork,
} from './api.js';
import { todayLabel, esc } from './utils.js';
import { renderDashboard, renderLibrary, renderSagas, renderRecommendations, renderRoulette, renderRouletteResult } from './views.js';
import {
  closeModal, openWorkModal, openSagaModal, doMetadataSearch, chooseMetadataResult,
  chooseSagaSuggestion, submitWorkForm, submitSagaForm,
} from './modal.js';

const viewRoot = document.getElementById('viewRoot');
const pageHeading = document.getElementById('pageHeading');
const sidebar = document.getElementById('sidebar');
const modalLayer = document.getElementById('modalLayer');
const toastRegion = document.getElementById('toastRegion');
const pageTitles = { dashboard: 'Resumen', library: 'Mi biblioteca', sagas: 'Sagas', recommendations: 'Para ti', roulette: '¿Qué veo hoy?' };
let currentRoute = 'dashboard';
let libraryFilters = { q: '', status: 'all', kind: 'all' };
let settingsCache = { providers: {} };
let selectedMood = 'all';
let searchDelay = null;

function toast(message, type = 'success') {
  const node = document.createElement('div');
  node.className = `toast ${type}`;
  node.textContent = message;
  toastRegion.append(node);
  window.setTimeout(() => node.remove(), 3400);
}

function navigate(route) {
  if (!pageTitles[route]) return;
  currentRoute = route;
  window.location.hash = route;
  pageHeading.textContent = pageTitles[route];
  document.querySelectorAll('[data-route]').forEach(button => {
    button.classList.toggle('active', button.dataset.route === route && button.classList.contains('nav-item'));
  });
  sidebar.classList.remove('open');
  renderCurrentPage();
}

async function renderCurrentPage() {
  viewRoot.innerHTML = '<div class="loading-state"><div class="loading-spinner"></div><span>Actualizando tu biblioteca…</span></div>';
  try {
    if (currentRoute === 'dashboard') {
      const [stats, works, recommendations] = await Promise.all([getStats(), getWorks(), getRecommendations(6)]);
      document.getElementById('navLibraryCount').textContent = stats.total_works;
      viewRoot.innerHTML = renderDashboard({ stats, works, recommendations });
    } else if (currentRoute === 'library') {
      const query = new URLSearchParams();
      if (libraryFilters.q) query.set('q', libraryFilters.q);
      if (libraryFilters.status !== 'all') query.set('status', libraryFilters.status);
      if (libraryFilters.kind !== 'all') query.set('kind', libraryFilters.kind);
      const works = await api(`/works?${query.toString()}`);
      const stats = await getStats();
      document.getElementById('navLibraryCount').textContent = stats.total_works;
      viewRoot.innerHTML = renderLibrary(works, libraryFilters);
    } else if (currentRoute === 'sagas') {
      const sagas = await getSagas();
      viewRoot.innerHTML = renderSagas(sagas);
      const stats = await getStats();
      document.getElementById('navLibraryCount').textContent = stats.total_works;
    } else if (currentRoute === 'recommendations') {
      const items = await getRecommendations(20);
      viewRoot.innerHTML = renderRecommendations(items);
    } else if (currentRoute === 'roulette') {
      selectedMood = 'all';
      viewRoot.innerHTML = renderRoulette();
      const range = document.getElementById('rouletteTime');
      range?.addEventListener('input', () => {
        const value = Number(range.value);
        document.getElementById('rouletteTimeLabel').textContent = value === 0 ? 'Sin límite' : `${value} min`;
      });
    }
  } catch (error) {
    viewRoot.innerHTML = `<div class="empty-state"><div class="empty-illustration">!</div><h3>No se pudo cargar la vista</h3><p>${esc(error.message)}</p><button class="button button-secondary button-small" data-action="reload">Reintentar</button></div>`;
    toast(error.message, 'error');
  }
}

async function openAddWork() {
  try {
    const [sagas, settings] = await Promise.all([getSagas(), getSettings()]);
    settingsCache = settings;
    openWorkModal(null, sagas, settings);
  } catch (error) { toast(error.message, 'error'); }
}

async function openEditWork(id) {
  try {
    const [work, sagas, settings] = await Promise.all([getWork(id), getSagas(), getSettings()]);
    settingsCache = settings;
    openWorkModal(work, sagas, settings);
  } catch (error) { toast(error.message, 'error'); }
}

async function handleAction(action, id, element) {
  try {
    if (action === 'open-add-work') return openAddWork();
    if (action === 'edit-work') return openEditWork(id);
    if (action === 'open-add-saga') return openSagaModal();
    if (action === 'close-modal') return closeModal();
    if (action === 'reload') return renderCurrentPage();
    if (action === 'advance-work') {
      const result = await advanceWork(id);
      toast(result.notice || (result.status === 'completed' ? 'Obra terminada. ¡Una historia más!' : `Avanzaste a la unidad ${result.current_unit}.`));
      return renderCurrentPage();
    }
    if (action === 'advance-saga') {
      const result = await advanceSaga(id);
      toast(result.is_complete ? 'Has terminado todas las entregas de esta saga.' : `La saga avanza a la unidad ${result.current_absolute}.`);
      return renderCurrentPage();
    }
    if (action === 'set-saga-position') {
      const input = document.getElementById(`saga-position-${id}`);
      const absolute = Number(input?.value);
      if (!Number.isInteger(absolute) || absolute < 1) throw new Error('Introduce una unidad absoluta válida.');
      const result = await setSagaPosition(id, absolute);
      toast(result.is_complete ? 'Saga marcada como terminada.' : `Posición aplicada: unidad ${result.current_absolute}.`);
      return renderCurrentPage();
    }
    if (action === 'toggle-favorite') {
      const work = await getWork(id);
      await saveWork({ favorite: !work.favorite }, id);
      toast(work.favorite ? 'Quitado de favoritos.' : 'Añadido a favoritos.');
      return renderCurrentPage();
    }
    if (action === 'delete-work') {
      if (!window.confirm('¿Eliminar esta obra de tu biblioteca?')) return;
      await removeWork(id); toast('Obra eliminada.'); return renderCurrentPage();
    }
    if (action === 'delete-saga') {
      if (!window.confirm('¿Eliminar la saga? Las obras permanecerán en tu biblioteca, sin saga asignada.')) return;
      await deleteSaga(id); toast('Saga eliminada.'); return renderCurrentPage();
    }
  } catch (error) { toast(error.message, 'error'); }
}

async function drawRoulette() {
  const status = document.getElementById('rouletteStatus')?.value || 'planned';
  const maxMinutes = Number(document.getElementById('rouletteTime')?.value || 0);
  const payload = await getRoulettePick({ mood: selectedMood, status, max_minutes: maxMinutes });
  renderRouletteResult(payload);
}

// Navegación general y acciones declaradas en los elementos dinámicos.
document.addEventListener('click', async event => {
  const routeButton = event.target.closest('[data-route]');
  if (routeButton) { navigate(routeButton.dataset.route); return; }

  const moodButton = event.target.closest('[data-mood]');
  if (moodButton) {
    selectedMood = moodButton.dataset.mood;
    document.querySelectorAll('.mood-option').forEach(button => button.classList.toggle('selected', button === moodButton));
    return;
  }

  const metadataButton = event.target.closest('[data-metadata-index]');
  if (metadataButton) { chooseMetadataResult(metadataButton.dataset.metadataIndex); return; }

  const sagaSuggestion = event.target.closest('[data-saga-suggest]');
  if (sagaSuggestion) { chooseSagaSuggestion(sagaSuggestion.dataset.sagaSuggest); return; }

  const actionButton = event.target.closest('[data-action]');
  if (actionButton) { await handleAction(actionButton.dataset.action, actionButton.dataset.id, actionButton); return; }
});

document.getElementById('addWorkButton').addEventListener('click', openAddWork);
document.getElementById('menuToggle').addEventListener('click', () => sidebar.classList.toggle('open'));
document.getElementById('metadataSearchButton'); // El nodo solo existe dentro del diálogo.

modalLayer.addEventListener('click', event => {
  if (event.target === modalLayer) closeModal();
});
modalLayer.addEventListener('click', async event => {
  if (event.target.closest('#metadataSearchButton')) {
    const button = event.target.closest('#metadataSearchButton');
    button.disabled = true;
    await doMetadataSearch();
  }
});
modalLayer.addEventListener('submit', async event => {
  if (event.target.id === 'workForm') {
    await submitWorkForm(event, () => { toast('Obra guardada en tu biblioteca.'); renderCurrentPage(); });
  } else if (event.target.id === 'sagaForm') {
    await submitSagaForm(event, () => { toast('Saga creada. Añade sus entregas en el orden correcto.'); navigate('sagas'); });
  }
});
modalLayer.addEventListener('change', event => {
  if (event.target.id === 'workTitle') {
    const title = event.target.value.trim();
    if (title) {
      // La sugerencia también se activa al salir del campo desde el formulario.
      import('./api.js').then(({ suggestSaga }) => suggestSaga(title).then(items => {
        const target = document.getElementById('sagaSuggestions');
        if (!target || !items.length) return;
        target.innerHTML = `<span class="helper">Coincidencia de saga:</span>${items.map(item => `<button type="button" data-saga-suggest="${item.id}">${esc(item.name)} · ${Math.round(item.match * 100)}%</button>`).join('')}`;
      }).catch(() => {}));
    }
  }
});

viewRoot.addEventListener('input', event => {
  if (event.target.id === 'librarySearch') {
    libraryFilters.q = event.target.value;
    window.clearTimeout(searchDelay);
    searchDelay = window.setTimeout(renderCurrentPage, 220);
  }
});
viewRoot.addEventListener('change', event => {
  if (event.target.id === 'libraryStatus') { libraryFilters.status = event.target.value; renderCurrentPage(); }
  if (event.target.id === 'libraryKind') { libraryFilters.kind = event.target.value; renderCurrentPage(); }
});
viewRoot.addEventListener('click', async event => {
  if (event.target.closest('#drawButton')) {
    const button = event.target.closest('#drawButton');
    button.disabled = true; button.textContent = 'Sorteando…';
    try { await drawRoulette(); } catch (error) { toast(error.message, 'error'); }
    finally { button.disabled = false; button.textContent = '◉ Sorpréndeme'; }
  }
});

document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && modalLayer.classList.contains('open')) closeModal();
});

async function boot() {
  document.getElementById('todayLabel').textContent = todayLabel();
  try {
    await api('/health');
    document.getElementById('serverStatus').textContent = 'Biblioteca local conectada';
  } catch {
    document.getElementById('serverStatus').textContent = 'Sin conexión con el servidor';
    document.querySelector('.status-dot').style.background = 'var(--red)';
  }
  const route = window.location.hash.replace('#', '');
  currentRoute = pageTitles[route] ? route : 'dashboard';
  if (!window.location.hash) window.history.replaceState(null, '', '#dashboard');
  pageHeading.textContent = pageTitles[currentRoute];
  document.querySelectorAll('.nav-item').forEach(button => button.classList.toggle('active', button.dataset.route === currentRoute));
  renderCurrentPage();
}

window.addEventListener('hashchange', () => {
  const route = window.location.hash.replace('#', '');
  if (pageTitles[route] && route !== currentRoute) {
    currentRoute = route;
    pageHeading.textContent = pageTitles[route];
    document.querySelectorAll('.nav-item').forEach(button => button.classList.toggle('active', button.dataset.route === route));
    renderCurrentPage();
  }
});

boot();
