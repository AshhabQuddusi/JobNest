const board = document.querySelector('[data-job-board]');

if (board) {
  const panel = board.querySelector('[data-job-preview-panel]');
  const dialog = board.querySelector('[data-job-preview-dialog]');
  const triggers = [...board.querySelectorAll('[data-job-preview]')];

  if (panel) {
    const desktop = window.matchMedia('(min-width: 761px)');
    const previewStatus = panel.querySelector('[data-job-preview-status]');
    const panelContent = panel.querySelector('[data-job-preview-content]');
    const dialogContent = dialog.querySelector('[data-job-preview-content]');
    const supportsDialog = typeof dialog.showModal === 'function';
    let selected = triggers[0];

    const syncPreviewControls = () => {
      for (const trigger of triggers) {
        if (desktop.matches) {
          trigger.setAttribute('aria-controls', panel.id);
          trigger.setAttribute('aria-pressed', String(trigger === selected));
          trigger.removeAttribute('aria-haspopup');
        } else {
          trigger.removeAttribute('aria-controls');
          trigger.removeAttribute('aria-pressed');
          if (supportsDialog) trigger.setAttribute('aria-haspopup', 'dialog');
        }
      }
    };

    panel.hidden = false;
    board.classList.add('field-board-enhanced');

    for (const trigger of triggers) {
      trigger.hidden = false;
      trigger.addEventListener('click', () => {
        const template = trigger.closest('[data-job-row]').querySelector('template');

        if (!desktop.matches && supportsDialog) {
          dialogContent.replaceChildren(template.content.cloneNode(true));
          dialog.showModal();
          return;
        }

        if (!desktop.matches) {
          window.location.assign(template.content.querySelector('a').href);
          return;
        }

        selected = trigger;
        syncPreviewControls();
        panelContent.replaceChildren(template.content.cloneNode(true));
        previewStatus.textContent = `Preview showing ${panelContent.querySelector('h2').textContent}`;
      });
    }

    desktop.addEventListener('change', () => {
      if (desktop.matches && dialog.open) dialog.close();
      syncPreviewControls();
    });
    syncPreviewControls();
  }
}

const copyLink = document.querySelector('[data-copy-link]');
if (copyLink && navigator.clipboard) {
  copyLink.hidden = false;
  const status = document.querySelector('[data-copy-status]');
  copyLink.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(window.location.href.split('#')[0]);
      copyLink.textContent = 'Link copied';
      status.textContent = 'Job link copied to clipboard.';
    } catch {
      copyLink.textContent = 'Copy from address bar';
      status.textContent = 'Select the job URL in your address bar and copy it.';
    }
  });
}

for (const toggle of document.querySelectorAll('[data-password-toggle]')) {
  const password = document.getElementById(toggle.getAttribute('aria-controls'));
  toggle.hidden = false;
  toggle.addEventListener('click', () => {
    const show = password.type === 'password';
    password.type = show ? 'text' : 'password';
    toggle.textContent = show ? 'Hide' : 'Show';
    toggle.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
  });
}

const roleForm = document.querySelector('[data-role-form]');
if (roleForm) {
  const company = roleForm.querySelector('[data-company-field]');
  const companyInput = company.querySelector('input');
  const syncRole = () => {
    const recruiter = roleForm.elements.role.value === 'recruiter';
    company.hidden = !recruiter;
    companyInput.disabled = !recruiter;
  };

  for (const radio of roleForm.elements.role) radio.addEventListener('change', syncRole);
  syncRole();
}
