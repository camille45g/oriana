(() => {
  let catalog = [];

  const state = {
    dial: 'all', // 'all' | 'pure' | 'spec'
    series: 'ALL',
    query: '',
    filtered: [],
    lightboxIndex: -1,
    zoomed: false,
    panX: 0,
    panY: 0,
  };

  // DOM elements
  const galleryGrid = document.getElementById('galleryGrid');
  const emptyState = document.getElementById('emptyState');
  const emptyMessage = document.getElementById('emptyMessage');
  const resultCount = document.getElementById('resultCount');
  const searchInput = document.getElementById('searchInput');
  const clearSearchBtn = document.getElementById('clearSearchBtn');
  const resetFilterBtn = document.getElementById('resetFilterBtn');
  const seriesFilter = document.getElementById('seriesFilter');
  const dialTabs = document.querySelectorAll('.dial-tab');

  // Lightbox elements
  const lightbox = document.getElementById('lightbox');
  const lightboxBackdrop = document.getElementById('lightboxBackdrop');
  const lbImageWrap = document.getElementById('lbImageWrap');
  const lbImage = document.getElementById('lbImage');
  const lbCounter = document.getElementById('lbCounter');
  const lbNo = document.getElementById('lbNo');
  const lbCode = document.getElementById('lbCode');
  const lbTag = document.getElementById('lbTag');
  const lbSpecs = document.getElementById('lbSpecs');
  const lbMovementPill = document.getElementById('lbMovementPill');
  const lbMovement = document.getElementById('lbMovement');
  const lbSizePill = document.getElementById('lbSizePill');
  const lbCaseSize = document.getElementById('lbCaseSize');
  const lbPrevBtn = document.getElementById('lbPrevBtn');
  const lbNextBtn = document.getElementById('lbNextBtn');
  const lbCloseBtn = document.getElementById('lbCloseBtn');
  const lbZoomBtn = document.getElementById('lbZoomBtn');
  const lbCopyBtn = document.getElementById('lbCopyBtn');
  const toastEl = document.getElementById('toast');

  let toastTimer = null;
  function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove('show'), 2000);
  }

  async function copyInquiryCode(item) {
    const specParts = [];
    if (item.movement) specParts.push(`Movement: ${item.movement}`);
    if (item.caseSize) specParts.push(`Size: ${item.caseSize}`);
    const specSuffix = specParts.length ? ` | ${specParts.join(' | ')}` : '';
    const text = `${item.no} (Model: ${item.code}${specSuffix})`;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
      }
      showToast(`Copied: ${text}`);
    } catch {
      showToast(`Code: ${text}`);
    }
  }

  // Build series chips
  function initSeriesChips() {
    const counts = new Map();
    catalog.forEach((item) => {
      counts.set(item.series, (counts.get(item.series) || 0) + 1);
    });

    const frag = document.createDocumentFragment();
    const allChip = document.createElement('button');
    allChip.className = 'series-chip active';
    allChip.type = 'button';
    allChip.dataset.series = 'ALL';
    allChip.textContent = `All Series (${catalog.length})`;
    frag.appendChild(allChip);

    Array.from(counts.entries())
      .sort((a, b) => a[0].localeCompare(b[0], undefined, { numeric: true }))
      .forEach(([series, count]) => {
        const chip = document.createElement('button');
        chip.className = 'series-chip';
        chip.type = 'button';
        chip.dataset.series = series;
        chip.textContent = `${series} (${count})`;
        frag.appendChild(chip);
      });

    seriesFilter.innerHTML = '';
    seriesFilter.appendChild(frag);
  }

  function applyFilters() {
    const q = state.query.trim().toLowerCase();
    state.filtered = catalog.filter((item) => {
      if (state.dial === 'pure' && item.hasSpecText) return false;
      if (state.dial === 'spec' && !item.hasSpecText) return false;
      if (state.series !== 'ALL' && item.series !== state.series) return false;
      if (q) {
        const hay = `${item.no} ${item.code} ${item.series} ${item.movement || ''} ${item.caseSize || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    renderGallery();
  }

  function renderGallery() {
    resultCount.textContent = `${state.filtered.length} ${state.filtered.length === 1 ? 'Model' : 'Models'}`;
    if (state.filtered.length === 0) {
      galleryGrid.innerHTML = '';
      emptyMessage.textContent = 'No matching models found.';
      resetFilterBtn.hidden = false;
      emptyState.hidden = false;
      return;
    }
    emptyState.hidden = true;

    const frag = document.createDocumentFragment();
    state.filtered.forEach((item, idx) => {
      const card = document.createElement('article');
      card.className = 'watch-card';

      const media = document.createElement('div');
      media.className = 'card-media';
      media.addEventListener('click', () => openLightbox(idx));

      const img = document.createElement('img');
      img.src = item.thumb || item.src;
      img.alt = `${item.no} Model ${item.code}`;
      img.loading = 'lazy';
      img.decoding = 'async';
      media.appendChild(img);

      if (item.movement || item.caseSize) {
        const hoverSpecs = document.createElement('div');
        hoverSpecs.className = 'card-hover-specs';
        let rowsHtml = '';
        if (item.movement) {
          rowsHtml += `<div class="card-hover-row"><span class="card-hover-label">Movement</span><span class="card-hover-value">${item.movement}</span></div>`;
        }
        if (item.caseSize) {
          rowsHtml += `<div class="card-hover-row"><span class="card-hover-label">Case Size</span><span class="card-hover-value">${item.caseSize}</span></div>`;
        }
        hoverSpecs.innerHTML = rowsHtml;
        media.appendChild(hoverSpecs);
      }

      const footer = document.createElement('div');
      footer.className = 'card-footer';

      const codes = document.createElement('div');
      codes.className = 'card-codes';
      codes.innerHTML = `
        <span class="card-no">${item.no}</span>
        <span class="card-model" title="${item.code}">${item.code}</span>
      `;

      const copyBtn = document.createElement('button');
      copyBtn.className = 'copy-mini-btn';
      copyBtn.type = 'button';
      copyBtn.title = `Copy code ${item.no} (${item.code})`;
      copyBtn.setAttribute('aria-label', `Copy code ${item.no}`);
      copyBtn.innerHTML = `
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
          <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
        </svg>
      `;
      copyBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        copyInquiryCode(item);
      });

      footer.appendChild(codes);
      footer.appendChild(copyBtn);
      card.appendChild(media);
      card.appendChild(footer);
      frag.appendChild(card);
    });

    galleryGrid.innerHTML = '';
    galleryGrid.appendChild(frag);
  }

  // Lightbox controls
  function resetZoom() {
    state.zoomed = false;
    state.panX = 0;
    state.panY = 0;
    lbImageWrap.classList.remove('zoomed');
    lbImage.style.transform = 'translate(0px, 0px) scale(1)';
  }

  function toggleZoom() {
    if (state.zoomed) {
      resetZoom();
    } else {
      state.zoomed = true;
      state.panX = 0;
      state.panY = 0;
      lbImageWrap.classList.add('zoomed');
      lbImage.style.transform = 'translate(0px, 0px) scale(2.2)';
    }
  }

  function updateLightboxView() {
    if (state.lightboxIndex < 0 || state.lightboxIndex >= state.filtered.length) return;
    const item = state.filtered[state.lightboxIndex];
    resetZoom();
    lbImage.src = item.src;
    lbImage.alt = `${item.no} Model ${item.code}`;
    lbCounter.textContent = `${state.lightboxIndex + 1} / ${state.filtered.length}`;
    lbNo.textContent = item.no;
    lbCode.textContent = `Model ${item.code}`;
    lbTag.hidden = !item.hasSpecText;

    const hasMovement = Boolean(item.movement);
    const hasSize = Boolean(item.caseSize);
    lbMovement.textContent = item.movement || '';
    lbMovementPill.hidden = !hasMovement;
    lbCaseSize.textContent = item.caseSize || '';
    lbSizePill.hidden = !hasSize;
    lbSpecs.hidden = !(hasMovement || hasSize);

    // Preload neighbors for instant switching
    const prevIdx = (state.lightboxIndex - 1 + state.filtered.length) % state.filtered.length;
    const nextIdx = (state.lightboxIndex + 1) % state.filtered.length;
    [prevIdx, nextIdx].forEach((i) => {
      const preload = new Image();
      preload.src = state.filtered[i].src;
    });
  }

  function openLightbox(index) {
    state.lightboxIndex = index;
    lightbox.hidden = false;
    document.body.style.overflow = 'hidden';
    updateLightboxView();
  }

  function closeLightbox() {
    lightbox.hidden = true;
    document.body.style.overflow = '';
    state.lightboxIndex = -1;
    resetZoom();
  }

  function stepLightbox(delta) {
    if (state.filtered.length <= 1) return;
    state.lightboxIndex = (state.lightboxIndex + delta + state.filtered.length) % state.filtered.length;
    updateLightboxView();
  }

  // Events
  dialTabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      dialTabs.forEach((t) => {
        t.classList.remove('active');
        t.setAttribute('aria-selected', 'false');
      });
      tab.classList.add('active');
      tab.setAttribute('aria-selected', 'true');
      state.dial = tab.dataset.dial;
      applyFilters();
    });
  });

  seriesFilter.addEventListener('click', (e) => {
    const chip = e.target.closest('.series-chip');
    if (!chip) return;
    seriesFilter.querySelectorAll('.series-chip').forEach((c) => c.classList.remove('active'));
    chip.classList.add('active');
    state.series = chip.dataset.series;
    applyFilters();
  });

  searchInput.addEventListener('input', () => {
    state.query = searchInput.value;
    clearSearchBtn.hidden = !state.query;
    applyFilters();
  });

  clearSearchBtn.addEventListener('click', () => {
    searchInput.value = '';
    state.query = '';
    clearSearchBtn.hidden = true;
    applyFilters();
    searchInput.focus();
  });

  resetFilterBtn.addEventListener('click', () => {
    searchInput.value = '';
    state.query = '';
    clearSearchBtn.hidden = true;
    state.dial = 'all';
    state.series = 'ALL';
    dialTabs.forEach((t) => {
      const isAll = t.dataset.dial === 'all';
      t.classList.toggle('active', isAll);
      t.setAttribute('aria-selected', String(isAll));
    });
    seriesFilter.querySelectorAll('.series-chip').forEach((c) => {
      c.classList.toggle('active', c.dataset.series === 'ALL');
    });
    applyFilters();
  });

  lbPrevBtn.addEventListener('click', () => stepLightbox(-1));
  lbNextBtn.addEventListener('click', () => stepLightbox(1));
  lbCloseBtn.addEventListener('click', closeLightbox);
  lightboxBackdrop.addEventListener('click', closeLightbox);
  lbZoomBtn.addEventListener('click', toggleZoom);
  lbCopyBtn.addEventListener('click', () => {
    const item = state.filtered[state.lightboxIndex];
    if (item) copyInquiryCode(item);
  });

  // Double-click to zoom, drag to pan when zoomed
  let isDragging = false;
  let dragStartX = 0;
  let dragStartY = 0;
  let origPanX = 0;
  let origPanY = 0;

  lbImageWrap.addEventListener('dblclick', toggleZoom);

  lbImageWrap.addEventListener('pointerdown', (e) => {
    if (!state.zoomed) return;
    isDragging = true;
    dragStartX = e.clientX;
    dragStartY = e.clientY;
    origPanX = state.panX;
    origPanY = state.panY;
    lbImageWrap.setPointerCapture(e.pointerId);
  });

  lbImageWrap.addEventListener('pointermove', (e) => {
    if (!isDragging || !state.zoomed) return;
    state.panX = Math.max(-240, Math.min(240, origPanX + (e.clientX - dragStartX)));
    state.panY = Math.max(-240, Math.min(240, origPanY + (e.clientY - dragStartY)));
    lbImage.style.transform = `translate(${state.panX}px, ${state.panY}px) scale(2.2)`;
  });

  lbImageWrap.addEventListener('pointerup', () => {
    isDragging = false;
  });

  // Touch swipe for mobile prev/next
  let touchStartX = 0;
  let touchStartY = 0;
  const lbStage = document.getElementById('lbStage');
  lbStage.addEventListener('touchstart', (e) => {
    if (state.zoomed || e.touches.length !== 1) return;
    touchStartX = e.touches[0].clientX;
    touchStartY = e.touches[0].clientY;
  }, { passive: true });

  lbStage.addEventListener('touchend', (e) => {
    if (state.zoomed || e.changedTouches.length !== 1) return;
    const dx = e.changedTouches[0].clientX - touchStartX;
    const dy = e.changedTouches[0].clientY - touchStartY;
    if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy) * 1.2) {
      stepLightbox(dx < 0 ? 1 : -1);
    }
  }, { passive: true });

  // Keyboard navigation
  document.addEventListener('keydown', (e) => {
    if (lightbox.hidden) return;
    if (e.key === 'Escape') closeLightbox();
    else if (e.key === 'ArrowLeft') stepLightbox(-1);
    else if (e.key === 'ArrowRight') stepLightbox(1);
  });

  // Dynamically load images.json (newest photos first)
  async function loadCatalog() {
    try {
      const res = await fetch(`./images.json?v=${Date.now()}`, { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      catalog = Array.isArray(data) ? data : (Array.isArray(data.images) ? data.images : []);
      initSeriesChips();
      applyFilters();
    } catch (err) {
      console.error('Failed to load images.json:', err);
      resultCount.textContent = 'Load Failed';
      emptyMessage.textContent = 'Unable to load images.json. Please open this catalog via HTTP server or Cloudflare Pages.';
      resetFilterBtn.hidden = true;
      emptyState.hidden = false;
    }
  }

  loadCatalog();
})();
