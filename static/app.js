function copyTextFromElement(targetId, button) {
  const source = document.getElementById(targetId);
  if (!source) {
    return;
  }

  navigator.clipboard.writeText(source.innerText).then(() => {
    const originalText = button.dataset.originalText || button.innerText;
    button.dataset.originalText = originalText;
    button.innerText = "Copied";
    window.setTimeout(() => {
      button.innerText = originalText;
    }, 1600);
  }).catch(() => {
    button.innerText = "Copy failed";
  });
}

function autoResizeTextareas() {
  document.querySelectorAll("textarea").forEach((textarea) => {
    const resize = () => {
      textarea.style.height = "auto";
      textarea.style.height = `${textarea.scrollHeight}px`;
    };

    resize();
    textarea.addEventListener("input", resize);
  });
}

function scrollToSavedEntry() {
  const highlightedEntry = document.querySelector(".entry-card.is-highlighted");
  if (!highlightedEntry) {
    return;
  }

  highlightedEntry.scrollIntoView({
    behavior: "smooth",
    block: "center",
  });
}

document.addEventListener("DOMContentLoaded", () => {
  autoResizeTextareas();
  scrollToSavedEntry();

  document.querySelectorAll("[data-copy-target]").forEach((button) => {
    button.addEventListener("click", () => {
      copyTextFromElement(button.dataset.copyTarget, button);
    });
  });
});
