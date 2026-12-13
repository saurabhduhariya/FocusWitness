(() => {
  const triggerLabel = "Open settings";
  const dialog = document.querySelector('dialog[aria-labelledby="dialog-title"]');
  const subject = document.getElementById('dialog-subject');
  const dismissBtn = document.getElementById('dismiss-btn');
  let invokerButton = null;

  function findTrigger(subjectName) {
    for (const grp of document.querySelectorAll('section[role="group"]')) {
      const heading = grp.querySelector('h2');
      if (!heading || heading.textContent.trim() !== subjectName) {
        continue;
      }
      for (const btn of grp.querySelectorAll('button')) {
        if (btn.textContent.trim() === triggerLabel) {
          return btn;
        }
      }
    }
    return null;
  }

  for (const grp of document.querySelectorAll('section[role="group"]')) {
    const heading = grp.querySelector('h2');
    if (!heading) {
      continue;
    }
    const labelText = heading.textContent.trim();
    for (const button of grp.querySelectorAll('button')) {
      if (button.textContent.trim() !== triggerLabel) {
        continue;
      }
      button.addEventListener('click', () => {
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
    const target = findTrigger("Harbor");
    if (target && target.isConnected) {
      target.focus();
    }
  });
})();
