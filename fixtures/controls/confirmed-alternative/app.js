(() => {
  const rootContainer = document.querySelector('table[aria-label="Bookings"]');
  const itemSelector = 'tbody tr';
  const labelSelector = 'th[scope="row"]';
  const triggerLabel = "Edit";
  const dialog = document.querySelector('dialog[aria-labelledby="dialog-title"]');
  const subject = document.getElementById('dialog-subject');
  const dismissBtn = document.getElementById('dismiss-btn');
  let invokerButton = null;

  function findTrigger(subjectName) {
    const items = rootContainer.querySelectorAll(itemSelector);
    for (const item of items) {
      const label = item.querySelector(labelSelector);
      const button = item.querySelector('button');
      if (
        label &&
        button &&
        label.textContent.trim() === subjectName &&
        button.textContent.trim() === triggerLabel
      ) {
        return button;
      }
    }
    return null;
  }

  for (const item of rootContainer.querySelectorAll(itemSelector)) {
    const label = item.querySelector(labelSelector);
    const button = item.querySelector('button');
    if (!label || !button || button.textContent.trim() !== triggerLabel) {
      continue;
    }
    const labelText = label.textContent.trim();
    button.addEventListener('click', () => {
      invokerButton = button;
      subject.textContent = labelText;
      dialog.showModal();
      dismissBtn.focus();
    });
  }

  dismissBtn.addEventListener('click', () => {
    dialog.close();
  });

  dialog.addEventListener('cancel', (event) => {
    event.preventDefault();
    dialog.close();
  });

  dialog.addEventListener('close', () => {
    if (invokerButton && invokerButton.isConnected) {
      invokerButton.remove();
    }
    const toolbarAction = document.getElementById('toolbar-action');
    if (toolbarAction && toolbarAction.isConnected) {
      toolbarAction.focus();
    }
  });
})();
