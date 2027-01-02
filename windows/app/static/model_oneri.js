/* Model önerisi: marka seçiliyse, yazdıkça EN FAZLA 4 öneri gösterir (Renault + "c" -> Clio, Captur ...).
   Öneriler data/markalar.txt dosyasından gelir (/liste/modeller.json); sıra dükkânda en çok kayıtlı model önce olacak şekildedir.
   Kutu boşken kutuya dokununca o markanın en çok kullanılan 4 modeli çıkar. Serbest yazı her zaman kabul edilir. */
(function(){
  var girdiler=document.querySelectorAll('input[name=model]'); if(!girdiler.length) return;
  var ENFAZLA=4, veri=null, bekle=null;
  var HARF={'ı':'i','İ':'i','I':'i','ş':'s','Ş':'s','ğ':'g','Ğ':'g','ü':'u','Ü':'u','ö':'o','Ö':'o','ç':'c','Ç':'c','â':'a','î':'i','û':'u'};
  function sade(s){return String(s).replace(/[ıİIşŞğĞüÜöÖçÇâîû]/g,function(c){return HARF[c];}).toLowerCase().trim();}
  function yukle(){
    if(!bekle) bekle=fetch('/liste/modeller.json',{credentials:'same-origin',cache:'no-store'})
      .then(function(r){return r.ok?r.json():{};}).catch(function(){return {};}).then(function(j){veri=j;return j;});
    return bekle;
  }
  function eslestir(liste,q){
    q=sade(q); if(!q) return liste.slice(0,ENFAZLA);   // kutu boşken: bu markada en çok kullanılan modeller (sıra sunucudan gelir)
    var bas=[],kelime=[],icinde=[];
    liste.forEach(function(m){
      var s=sade(m); if(s===q) return;
      if(s.indexOf(q)===0) bas.push(m);
      else if(s.split(/[\s\-\/.]+/).some(function(k){return k.indexOf(q)===0;})) kelime.push(m);
      else if(q.length>=2 && s.indexOf(q)>0) icinde.push(m);
    });
    return bas.concat(kelime,icinde).slice(0,ENFAZLA);
  }
  girdiler.forEach(function(inp,i){
    var f=inp.closest('form'), sel=f&&f.querySelector('.marka-sec'); if(!sel) return;
    var kap=inp.parentNode; kap.classList.add('model-oneri-kap');
    var ul=document.createElement('ul'); ul.className='model-oneri'; ul.id='model-oneri-'+i; ul.setAttribute('role','listbox'); ul.hidden=true;
    kap.appendChild(ul);
    inp.setAttribute('role','combobox'); inp.setAttribute('aria-autocomplete','list'); inp.setAttribute('aria-controls',ul.id); inp.setAttribute('aria-expanded','false'); inp.setAttribute('autocomplete','off');
    var aktif=-1;
    function kapat(){ul.hidden=true; ul.textContent=''; aktif=-1; inp.setAttribute('aria-expanded','false'); inp.removeAttribute('aria-activedescendant');}
    var sustur=false;     // seçimden sonra gönderilen 'input' olayı listeyi yeniden açmasın
    function sec(m){inp.value=m; kapat(); sustur=true; try{inp.dispatchEvent(new Event('input',{bubbles:true}));}finally{sustur=false;}}
    function ciz(){
      if(sustur) return;
      if(inp.readOnly||inp.disabled){kapat();return;}                      // kayıtlı araçta model kilitli: öneri açılmaz
      var marka=sel.value; if(!marka||marka==='__diger__'){kapat();return;}
      yukle().then(function(j){
        if(sel.value!==marka) return;
        var r=eslestir(j[marka]||[],inp.value); ul.textContent=''; aktif=-1;
        if(!r.length||document.activeElement!==inp){kapat();return;}
        r.forEach(function(m,k){
          var li=document.createElement('li'); li.setAttribute('role','option'); li.id=ul.id+'-'+k; li.textContent=m; li.setAttribute('aria-selected','false');
          li.addEventListener('mousedown',function(e){e.preventDefault(); sec(m);});       // odak kutuda kalsın
          ul.appendChild(li);
        });
        ul.hidden=false; inp.setAttribute('aria-expanded','true');
        ul.classList.remove('yukari'); var kt=inp.getBoundingClientRect();     // altta yer yoksa (alt menü / ekran sonu) liste yukarı açılır
        if(kt.bottom+ul.offsetHeight+90>window.innerHeight && kt.top>ul.offsetHeight+10) ul.classList.add('yukari');
      });
    }
    function isaretle(k){
      var o=ul.children; if(!o.length) return; aktif=(k+o.length)%o.length;
      for(var n=0;n<o.length;n++){o[n].classList.toggle('aktif',n===aktif); o[n].setAttribute('aria-selected',n===aktif?'true':'false');}
      inp.setAttribute('aria-activedescendant',o[aktif].id);
    }
    inp.addEventListener('input',ciz); inp.addEventListener('focus',ciz);
    inp.addEventListener('blur',function(){setTimeout(kapat,120);});
    sel.addEventListener('change',kapat);
    inp.addEventListener('keydown',function(e){
      if(ul.hidden) return;
      if(e.key==='ArrowDown'){e.preventDefault(); isaretle(aktif+1);}
      else if(e.key==='ArrowUp'){e.preventDefault(); isaretle(aktif-1);}
      else if(e.key==='Enter'&&aktif>=0){e.preventDefault(); sec(ul.children[aktif].textContent);}
      else if(e.key==='Escape'){e.preventDefault(); kapat();}
    });
  });
})();
