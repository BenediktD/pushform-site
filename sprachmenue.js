// Sprachmenue aller Seiten (nav.langmenu mit details/summary).
// - Ein Klick auf eine Sprache merkt sie (pf_lang), damit die Startseite nicht
//   zuruecklenkt und die Unterseiten sie wieder anzeigen.
// - Schliesst bei Tippen/Klick daneben (pointerdown – iOS meldet auf reinen
//   Flaechen kein click), wenn der Fokus es verlaesst (Tab) und mit Esc (Fokus
//   zurueck auf den Knopf). Solange es offen ist, weicht die Download-Leiste.
(function () {
  var m = document.querySelector('.langmenu details');
  if (!m) return;
  m.querySelectorAll('a[data-lang]').forEach(function (a) {
    a.addEventListener('click', function () {
      try { localStorage.setItem('pf_lang', a.getAttribute('data-lang')); } catch (e) {}
    });
  });
  function zu() { if (m.open) m.open = false; }
  document.addEventListener('pointerdown', function (e) { if (!m.contains(e.target)) zu(); });
  m.addEventListener('focusout', function (e) { if (e.relatedTarget && !m.contains(e.relatedTarget)) zu(); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && m.open) { zu(); m.querySelector('summary').focus(); }
  });
  m.addEventListener('toggle', function () { document.documentElement.classList.toggle('lm-open', m.open); });
})();
