// Hasar haritası: parçaya dokun -> Hafif/Çizik işaretlenir ve alttan panel açılır (tür + şiddet). Veri gizli "hasar" alanında JSON.
(function () {
  'use strict';
  var TUR = { cizik: 'Çizik', gocuk: 'Göçük', kirik: 'Kırık / Çatlak' }, HARF = { cizik: 'Ç', gocuk: 'G', kirik: 'K' };
  var SID = { hafif: 'Hafif', orta: 'Orta', agir: 'Ağır' };
  function basla(kutu) {
    var girdi = kutu.querySelector('.hasar-girdi'), svg = kutu.querySelector('svg'), liste = kutu.querySelector('.hasar-liste');
    var say = kutu.querySelector('.hasar-say'), panel = kutu.querySelector('.hasar-panel'), hepsi = kutu.querySelector('.hasar-hepsini');
    var parcalar = [].slice.call(svg.querySelectorAll('.parca')), veri = {}, aktif = null;
    try { var v = JSON.parse(girdi.value || '{}'); if (v && typeof v === 'object') veri = v; } catch (e) { veri = {}; }
    parcalar.forEach(function (g) { var x = veri[g.dataset.k]; if (!x || !TUR[x[0]] || !SID[x[1]]) delete veri[g.dataset.k]; });
    var ozet = kutu.closest('details.hasar-ac'), ozetMetin = ozet && ozet.querySelector('.hasar-ozet-metin'), ozetBas = ozet && ozet.querySelector('summary');
    function kaydet() { girdi.value = Object.keys(veri).length ? JSON.stringify(veri) : ''; }
    function ad(k) { return svg.querySelector('[data-k="' + k + '"]').getAttribute('data-ad'); }
    function ciz() {
      var n = 0;
      parcalar.forEach(function (g) {
        var k = g.dataset.k, x = veri[k];
        g.setAttribute('class', 'parca' + (x ? ' s-' + x[1] : '') + (k === aktif ? ' secili' : ''));
        g.querySelector('text').textContent = x ? HARF[x[0]] : '';
        if (x) n++;
      });
      liste.innerHTML = '';
      parcalar.forEach(function (g) {
        var k = g.dataset.k, x = veri[k]; if (!x) return;
        var li = document.createElement('li'), b = document.createElement('button'), nk = document.createElement('span');
        b.type = 'button'; b.className = 'hasar-satir'; nk.className = 'nokta s-' + x[1];
        b.appendChild(nk); b.appendChild(document.createTextNode(ad(k) + ' · ' + TUR[x[0]] + ' · ' + SID[x[1]]));
        b.addEventListener('click', function () { ac(k); }); li.appendChild(b); liste.appendChild(li);
      });
      say.textContent = n ? n + ' parça' : 'yok'; say.className = 'hasar-say badge ms-1 ' + (n ? 'text-bg-warning' : 'text-bg-secondary');
      hepsi.hidden = !n;
      if (ozetMetin) { ozetMetin.textContent = n ? '🚗 Hasar · ' + n + ' parça' : '🚗 Hasar işaretle'; ozetBas.className = n ? 'var' : ''; }
    }
    function sec() {
      var x = veri[aktif]; if (!x) return;
      [].forEach.call(panel.querySelectorAll('[data-tur]'), function (b) { b.setAttribute('aria-pressed', b.dataset.tur === x[0]); });
      [].forEach.call(panel.querySelectorAll('[data-sid]'), function (b) { b.setAttribute('aria-pressed', b.dataset.sid === x[1]); });
    }
    function ac(k) {
      aktif = k; panel.hidden = false; panel.querySelector('.hasar-baslik').textContent = ad(k); sec(); ciz();
      var ilk = panel.querySelector('button'); if (ilk) ilk.focus({ preventScroll: true });
      var t = panel.querySelector('[aria-pressed="true"]'); if (t) t.focus();
    }
    function kapat() { panel.hidden = true; var k = aktif; aktif = null; ciz(); var g = k && svg.querySelector('[data-k="' + k + '"]'); if (g) g.focus({ preventScroll: true }); }
    function dokun(g) { var k = g.dataset.k; if (!veri[k]) { veri[k] = ['cizik', 'hafif']; kaydet(); } ac(k); }
    parcalar.forEach(function (g) {
      g.addEventListener('click', function () { dokun(g); });
      g.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); dokun(g); } });
    });
    panel.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b || !aktif) return;
      if (b.dataset.tur) { veri[aktif][0] = b.dataset.tur; kaydet(); sec(); ciz(); }
      else if (b.dataset.sid) { veri[aktif][1] = b.dataset.sid; kaydet(); sec(); ciz(); }
      else if (b.classList.contains('hasar-temizle')) { delete veri[aktif]; kaydet(); kapat(); }
      else if (b.classList.contains('hasar-tamam') || b.classList.contains('hasar-kapat')) kapat();
    });
    panel.querySelector('.hasar-perde').addEventListener('click', kapat);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !panel.hidden) kapat(); });
    panel.addEventListener('keydown', function (e) {      // Tab panelin dışına kaçmasın (modal pencere)
      if (e.key !== 'Tab') return;
      var f = [].filter.call(panel.querySelectorAll('button,[href],input,select,textarea,[tabindex]:not([tabindex="-1"])'), function (x) { return !x.disabled && x.offsetParent !== null; });
      if (!f.length) return;
      var ilk = f[0], son = f[f.length - 1];
      if (e.shiftKey && document.activeElement === ilk) { e.preventDefault(); son.focus(); } else if (!e.shiftKey && document.activeElement === son) { e.preventDefault(); ilk.focus(); }
    });
    hepsi.addEventListener('click', function () { veri = {}; kaydet(); ciz(); });
    kaydet(); ciz();
  }
  // Salt okunur hasar penceresi (iş emri kartındaki "Hasar · N parça" düğmesi)
  document.addEventListener('click', function (e) {
    var ac = e.target.closest('[data-hasar-ac]');
    if (ac) { var p = ac.parentNode.querySelector('.hasar-panel'); if (p) p.hidden = false; return; }
    var m = e.target.closest('.hasar-modal'); if (!m) return;
    if (e.target.closest('.hasar-kapat') || e.target.closest('.hasar-perde')) m.querySelector('.hasar-panel').hidden = true;
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') [].forEach.call(document.querySelectorAll('.hasar-modal .hasar-panel'), function (p) { p.hidden = true; });
  });
  function hazir() { [].forEach.call(document.querySelectorAll('[data-hasar]'), basla); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', hazir); else hazir();
})();
