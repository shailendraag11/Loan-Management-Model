// ====== SIDEBAR TOGGLE ======
function toggleSidebar() {
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('sidebarOverlay');
  sidebar.classList.toggle('open');
  if (overlay) overlay.classList.toggle('open');
}

// ====== MODAL SYSTEM ======
function openModal(id) {
  const modal = document.getElementById(id);
  if (modal) {
    modal.classList.add('open');
    document.body.style.overflow = 'hidden';
  }
}

function closeModal(id) {
  const modal = document.getElementById(id);
  if (modal) {
    modal.classList.remove('open');
    document.body.style.overflow = '';
  }
}

// Close modal on backdrop click
document.addEventListener('click', function(e) {
  if (e.target.classList.contains('modal-overlay')) {
    e.target.classList.remove('open');
    document.body.style.overflow = '';
  }
});

// ====== TABS ======
function switchTab(tabId, btnEl) {
  // Hide all tab content in same container
  const container = btnEl.closest('.tab-container') || document;
  container.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
  container.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  const target = document.getElementById(tabId);
  if (target) target.classList.add('active');
  btnEl.classList.add('active');
}

// ====== CONFIRM ACTION ======
function confirmAction(message, formId) {
  const confirmOverlay = document.getElementById('confirmOverlay');
  const confirmMsg = document.getElementById('confirmMsg');
  const confirmBtn = document.getElementById('confirmOkBtn');
  if (!confirmOverlay) return;
  confirmMsg.textContent = message;
  confirmOverlay.classList.add('open');
  confirmBtn.onclick = function() {
    confirmOverlay.classList.remove('open');
    const form = document.getElementById(formId);
    if (form) form.submit();
  };
}

function closeConfirm() {
  const overlay = document.getElementById('confirmOverlay');
  if (overlay) overlay.classList.remove('open');
}

// ====== FORMAT CURRENCY ======
function formatINR(amount) {
  if (amount == null || isNaN(amount)) return '₹0.00';
  return '₹' + parseFloat(amount).toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  });
}

// ====== TABLE SORT ======
function sortTable(col, currentSort, currentDir, baseUrl) {
  let newDir = 'asc';
  if (col === currentSort) {
    newDir = currentDir === 'asc' ? 'desc' : 'asc';
  }
  const url = new URL(window.location.href);
  url.searchParams.set('sort_by', col);
  url.searchParams.set('sort_dir', newDir);
  window.location.href = url.toString();
}

// ====== FILTER FORM AUTO-SUBMIT ======
document.addEventListener('DOMContentLoaded', function() {
  // Auto-submit on select change
  document.querySelectorAll('.filter-auto-submit').forEach(el => {
    el.addEventListener('change', function() {
      this.closest('form').submit();
    });
  });

  // Tooltip init
  document.querySelectorAll('[data-tooltip]').forEach(el => {
    el.addEventListener('mouseenter', showTooltip);
    el.addEventListener('mouseleave', hideTooltip);
  });

  // Number input formatting
  document.querySelectorAll('input[data-format="currency"]').forEach(el => {
    el.addEventListener('blur', function() {
      const v = parseFloat(this.value.replace(/,/g, ''));
      if (!isNaN(v)) this.value = v.toFixed(2);
    });
  });
});

// ====== TOOLTIP ======
let tooltipEl = null;
function showTooltip(e) {
  if (!tooltipEl) {
    tooltipEl = document.createElement('div');
    tooltipEl.className = 'tooltip';
    tooltipEl.style.cssText = `
      position:fixed;background:#1a3a5c;color:#fff;padding:5px 10px;
      border-radius:4px;font-size:12px;z-index:9999;pointer-events:none;
      white-space:nowrap;box-shadow:0 2px 8px rgba(0,0,0,0.3);
    `;
    document.body.appendChild(tooltipEl);
  }
  tooltipEl.textContent = e.target.getAttribute('data-tooltip');
  tooltipEl.style.display = 'block';
  const rect = e.target.getBoundingClientRect();
  tooltipEl.style.top = (rect.top - 32) + 'px';
  tooltipEl.style.left = (rect.left + rect.width / 2 - tooltipEl.offsetWidth / 2) + 'px';
}
function hideTooltip() {
  if (tooltipEl) tooltipEl.style.display = 'none';
}

// ====== FILE UPLOAD PREVIEW ======
function previewImage(input, previewId) {
  const preview = document.getElementById(previewId);
  if (!preview || !input.files || !input.files[0]) return;
  const reader = new FileReader();
  reader.onload = function(e) {
    preview.src = e.target.result;
    preview.style.display = 'block';
  };
  reader.readAsDataURL(input.files[0]);
}

// ====== CLOSE CONFIRM DIALOG ON ESCAPE ======
document.addEventListener('keydown', function(e) {
  if (e.key === 'Escape') {
    document.querySelectorAll('.modal-overlay.open, .confirm-overlay.open').forEach(el => {
      el.classList.remove('open');
      document.body.style.overflow = '';
    });
  }
});
