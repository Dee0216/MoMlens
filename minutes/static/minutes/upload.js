(() => {
  const form = document.querySelector("form.upload");
  const select = document.getElementById("id_meeting");
  const newMeeting = document.getElementById("new-meeting-field");
  if (!form || !select || !newMeeting) return;

  const syncMeetingField = () => {
    newMeeting.hidden = select.value !== "";
  };
  select.addEventListener("change", syncMeetingField);
  syncMeetingField();

  const button = form.querySelector("button[type=submit]");
  const label = button.textContent;
  form.addEventListener("submit", () => {
    button.disabled = true;
    button.textContent = "Indexing…";
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      button.disabled = false;
      button.textContent = label;
    }
  });
})();
