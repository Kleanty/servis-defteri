/* Canlı form denetimi: yazarken doğrular; hatalı iken KAYDET butonu kapalı kalır, hatasız olunca açılır.
   Kullanım: <form data-dogrula> ve alana data-kural="tel eposta plaka km dolu url" (boşlukla birden çok).
   Kurallar sunucudaki (app.py) kurallarla aynıdır; sunucu yine de denetler, bu yalnız kullanıcıyı yönlendirir.
   Ek öznitelikler: data-ozel="#id" (plaka: 'özel/yabancı' kutusu işaretliyse biçim aranmaz),
   data-min / data-max (boşlukları kırpılmış uzunluk, 'dolu' ile birlikte). Yerel doğrulama (required, maxlength,
   type=email) de hesaba katılır. */
(function(){
  var TR={'İ':'I','ı':'I','Ş':'S','ş':'S','Ç':'C','ç':'C','Ğ':'G','ğ':'G','Ö':'O','ö':'O','Ü':'U','ü':'U'};
  function plakaTemiz(v){ return String(v||'').replace(/[İıŞşÇçĞğÖöÜü]/g,function(c){return TR[c];}).toUpperCase().replace(/[^0-9A-Z]/g,''); }
  var PLAKA=/^(0[1-9]|[1-7][0-9]|8[01])[A-Z]{1,3}[0-9]{2,4}$/;
  var EPOSTA=/^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]{2,}$/;
  var URLRE=/^https?:\/\/[\x21-\x7e]{4,200}$/;
  function telTemiz(t){ var d=String(t||'').replace(/\D/g,''); if(d.indexOf('90')===0&&d.length===12) d='0'+d.slice(2); else if(d.length===10&&d[0]!=='0') d='0'+d; return d; }

  var kurallar={
    tel:function(el,v){
      if(!v.trim()) return '';
      if(v===el.defaultValue) return '';                       // kayıtlı eski numara değişmediyse engelleme (sunucuyla aynı)
      var d=telTemiz(v);
      if(/[A-Za-zÇĞİÖŞÜçğıöşü]/.test(v)||!/^0[0-9]{10}$/.test(d))
        return '11 hane olmalı.';
      return '';
    },
    eposta:function(el,v){
      v=v.trim(); if(!v) return '';
      return (EPOSTA.test(v)&&v.length<=120)?'':'E-posta geçersiz.';
    },
    plaka:function(el,v,form){
      var t=plakaTemiz(v); if(!t) return 'Plaka yazılmalı.';
      var oz=el.getAttribute('data-ozel'), kutu=oz?form.querySelector(oz):null;
      if(kutu&&kutu.checked) return '';
      return PLAKA.test(t)?'':'Plaka biçimi geçersiz. Örnek: 35 ABC 123. Özel/yabancı plakaysa kutuyu işaretle.';
    },
    km:function(el,v){
      var d=v.replace(/\D/g,''); if(!d) return el.hasAttribute('required')?'Giriş KM yazılmalı.':'';   // boş: yalnız alan zorunluysa hata (iş emrinde km zaten boşsa boş kalabilir)
      if(/[^0-9.\s]/.test(v)) return 'KM yalnız rakam olmalı (örn. 185.000).';
      return String(parseInt(d,10)).length>7?'Giriş KM çok büyük görünüyor, kontrol et.':'';
    },
    dolu:function(el,v){
      var n=v.trim().length, mn=parseInt(el.getAttribute('data-min')||'1',10), mx=parseInt(el.getAttribute('data-max')||'0',10);
      if(!n) return 'Bu alan boş olamaz.';
      if(n<mn) return 'En az '+mn+' karakter olmalı.';
      if(mx&&n>mx) return 'En çok '+mx+' karakter olabilir.';
      return '';
    },
    teslim:function(el,v,form){                                 // yalnız 'Teslim' durumunda: diğer durumlarda gidiş zaten silinir
      var d=form.querySelector('[name=durum]:checked'), g=form.querySelector('[name=gelis_at]');
      if(!d||d.value!=='Tamamlandı'||!v||!g||!g.value) return '';
      return v<g.value?'Teslim, gelişten önce olamaz.':'';
    },
    url:function(el,v){
      v=v.trim(); if(!v) return 'Adres yazılmalı.';
      return URLRE.test(v)?'':'Adres http:// veya https:// ile başlamalı; Türkçe harf, boşluk ve www ile başlayan kısa yazım olmaz.';
    }
  };

  function kur(form){
    var btnler=[].slice.call(form.querySelectorAll('button:not([type]),button[type=submit]')).filter(function(b){return !b.hasAttribute('data-dg-yok');});
    if(!btnler.length) return;
    form.setAttribute('novalidate','');                        // tarayıcının kendi baloncuğu yerine bizim satır içi mesaj
    var alanlar=[].slice.call(form.querySelectorAll('[data-kural]'));
    var kirli=new WeakSet();
    var not=document.createElement('div'); not.className='dg-not small-muted'; not.setAttribute('aria-live','polite');
    var son=btnler[btnler.length-1], yer0=son.parentNode;
    if(yer0!==form&&/\b(d-flex|input-group|aksiyon|d-grid)\b/.test(yer0.className)) son=yer0;   // yan yana düğme satırının ALTINA koy
    son.parentNode.insertBefore(not,son.nextSibling);

    function mesaj(el){
      var v=el.value||'';
      var ks=(el.getAttribute('data-kural')||'').split(/\s+/).filter(Boolean);
      for(var i=0;i<ks.length;i++){ var k=kurallar[ks[i]]; if(k){ var m=k(el,v,form); if(m) return m; } }
      return '';
    }
    function ipucu(el){
      var h=el.nextElementSibling; if(h&&h.classList&&h.classList.contains('dg-hata')) return h;
      if(el.parentNode&&el.parentNode.classList.contains('input-group')) { h=el.parentNode.nextElementSibling; if(h&&h.classList&&h.classList.contains('dg-hata')) return h; }
      return null;
    }
    function goster(el,m){
      var h=ipucu(el);
      if(m){
        if(!h){ h=document.createElement('div'); h.className='dg-hata'; h.setAttribute('role','alert');
          var yer=(el.parentNode.classList.contains('input-group'))?el.parentNode:el; yer.insertAdjacentElement('afterend',h); }
        h.textContent='⛔ '+m; el.classList.add('is-invalid');
      } else { if(h) h.remove(); el.classList.remove('is-invalid'); }
    }
    function denetle(){
      var gecerli=true;
      alanlar.forEach(function(el){
        var m=mesaj(el); el.setCustomValidity(m||'');
        if(m) gecerli=false;
        goster(el, (m&&(kirli.has(el)||el.value.trim()))?m:'');   // boş ve dokunulmamış alanda baştan hata gösterme
      });
      if(!form.checkValidity()) gecerli=false;                   // required / maxlength / type=email / select
      btnler.forEach(function(b){ b.disabled=!gecerli; if(!gecerli) b.setAttribute('aria-disabled','true'); else b.removeAttribute('aria-disabled'); });
      not.textContent=gecerli?'':'Alanlar doğru olunca buton açılır.';
      not.hidden=gecerli;
      return gecerli;
    }
    form.addEventListener('input',function(e){ if(e.target&&e.target.setCustomValidity) kirli.add(e.target); setTimeout(denetle,0); });
    form.addEventListener('change',function(e){ if(e.target) kirli.add(e.target); setTimeout(denetle,0); });
    form.addEventListener('focusout',function(e){ if(e.target&&e.target.setCustomValidity){ kirli.add(e.target); denetle(); } });
    form.addEventListener('submit',function(e){ if(!denetle()){ e.preventDefault(); e.stopImmediatePropagation(); } });
    window.addEventListener('pageshow',function(){ setTimeout(denetle,0); });
    denetle(); setTimeout(denetle,50);                          // sayfa JS'leri (plaka biçimleyici vb.) değer yazdıktan sonra tekrar
  }
  function basla(){ [].forEach.call(document.querySelectorAll('form[data-dogrula]'),kur); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',basla); else basla();
})();
