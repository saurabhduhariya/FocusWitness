(() => {
  const rootContainer = document.querySelector('table[aria-label="Entries"]');
  const triggerLabel = "Edit";
  const dialog = document.querySelector('dialog[aria-labelledby="dialog-title"]');
  const subject = document.getElementById('dialog-subject');
  const dismissBtn = document.getElementById("dismiss-btn");
  const initialDialogFocus = document.getElementById('details-btn') || dismissBtn;
  let invokerButton = null;

  function findTrigger(subjectName) {
    for (const row of rootContainer.querySelectorAll('tbody tr')) {
      const header = row.querySelector('th[scope="row"]');
      if (!header || header.textContent.trim() !== subjectName) {
        continue;
      }
      for (const btn of row.querySelectorAll('button')) {
        if (btn.textContent.trim() === triggerLabel) {
          return btn;
        }
      }
    }
    return null;
  }

  for (const row of rootContainer.querySelectorAll('tbody tr')) {
    const header = row.querySelector('th[scope="row"]');
    if (!header) {
      continue;
    }
    const labelText = header.textContent.trim();
    for (const button of row.querySelectorAll('button')) {
      if (button.textContent.trim() !== triggerLabel) {
        continue;
      }
      button.addEventListener('click', () => {
      if (labelText === "Thistle") {
        return;
      }
      invokerButton = button;
      subject.textContent = labelText;
      dialog.showModal();
      dismissBtn.focus();
      });
    }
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
      invokerButton.focus();
    }
  });
})();
