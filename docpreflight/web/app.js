'use strict';
const $=s=>document.getElementById(s);
const token=document.querySelector('meta[name=docpreflight-token]').content;
const ru={
 prototype:'прототип',local:'Только локально',eyebrow:'ПРОВЕРКА ПЕРЕД ОТПРАВКОЙ',heading:'Узнайте, что содержится в документе.',subheading:'Найдите возможные конфиденциальные данные и отличия от шаблона, прежде чем передать файл.',
 start:'1. Выберите документ',document:'Word или PDF',filehint:'DOCX / PDF · до 16 МиБ',template:'Эталонный шаблон (необязательно)',templatehint:'DOCX · сравнение заявленного оформления',scan:'Проверить локально',privacy:'Файлы читаются в памяти и не изменяются. Отчёт остаётся в браузере, пока вы его не сохраните.',
 aiHeader:'2. ИИ-анализ текста',modelLabel:'Установленная модель Ollama',consent:'Разрешаю передать первые 4 000 извлечённых символов в локальную Ollama. Облачные функции Ollama отключены.',aiButton:'Проверить текст с ИИ',aiHint:'Необязательно. Нужна Ollama с локальной моделью. После запроса модель выгружается.',
 reportEyebrow:'РЕЗУЛЬТАТЫ',reportTitle:'Отчёт о проверке',export:'Скачать JSON',ready:'Выберите документ. Для основной проверки ИИ не нужен.',privacyN:'Конфиденциальность',formatN:'Оформление',coverageN:'Полнота проверки',filter:'Категория:',all:'Все',limitations:'Ограничения проверки',aiResult:'Советы ИИ (только фрагмент)',
 footer:'Это возможные замечания, не подтверждение безопасности. Всегда проверяйте оригинал. Автоматического удаления данных нет.',
 running:'Проверяю файл локально…',aiRunning:'Локальная модель анализирует фрагмент…',done:'Проверка завершена. Изучите замечания и ограничения.',none:'В выбранной категории замечаний не найдено. Это не гарантия их отсутствия.',choose:'Выберите DOCX или PDF.',size:'Файл больше 16 МиБ.',failed:'Проверка не выполнена: ',aiDone:'Рекомендации получены. Проверьте их вручную.',aiFailed:'ИИ-анализ не выполнен: ',templatePDF:'Шаблон поддерживается только для DOCX.'
};
const en={running:'Checking your file locally…',aiRunning:'Local model is reviewing the excerpt…',done:'Check complete. Review findings and limitations.',none:'No findings in this category. This does not guarantee their absence.',choose:'Choose a DOCX or PDF file.',size:'File exceeds 16 MiB.',failed:'Check failed: ',aiDone:'Suggestions ready. Review them yourself.',aiFailed:'AI review failed: ',templatePDF:'Template comparison is DOCX-only.'};
const defaults={};
document.querySelectorAll('[data-i]').forEach(e=>defaults[e.dataset.i]=e.textContent);
const translation={
 EMAIL:'Возможные адреса электронной почты.',PHONE:'Возможные номера телефонов (могут совпасть другие числа).',IBAN:'Возможные идентификаторы IBAN.',HIDDEN_TEXT:'Объявления скрытого текста: проверьте фактическую видимость.',COMMENTS:'Комментарии, включая возможные закрытые замечания.',TRACKED_CHANGES:'История исправлений может содержать удалённый текст.',METADATA:'Проверьте поля метаданных.',EXTERNAL_LINK:'Есть внешние связи: проверьте перед отправкой.',EMBEDDED:'Встроенные объекты или компоненты макросов.',DOUBLE_SPACE:'Несколько пробелов подряд: проверьте, намеренно ли это.',STYLE_DIFF:'Свойства стиля отличаются от эталона.',STYLE_UNKNOWN:'В шаблоне нет явного определения этого стиля.',DIRECT_DIFF:'Прямое форматирование абзаца отличается от шаблона.',RUN_FORMAT:'Шрифт или размер фрагмента отличается от шаблона (возможно, намеренно).',SECTION_DIFF:'Размер страницы или поля отличаются от шаблона.',SECTION_COUNT:'Количество разделов отличается: проверьте необходимость.',TOC_MISSING:'В шаблоне есть поле содержания, в документе оно не распознано.',ATTACHMENT:'Обнаружена структура вложенного файла.',ACTIVE_CONTENT:'Обнаружены активные действия или сценарии; не выполнялись.',ANNOTATION:'Аннотации или ссылки: проверьте содержимое.',NO_TEXT:'Текст не извлечён. Изображения и сканы не проверены.'
};
const limitTranslations=[
 ['DOCX structural','Только структурная проверка DOCX: нет визуального расчёта страниц, полного разбора наследования стилей, обновления полей и OCR.'],
 ['Headers/footers','Колонтитулы и комментарии проверяются как XML. Скрытый текст в стилях, изображения и данные вне проверенных частей могут быть пропущены.'],
 ['PDF text','Только проверка текста и структуры PDF: без OCR, визуальной проверки, анализа текста аннотаций и криминалистической проверки.'],
 ['Candidate findings','Это возможные замечания, не гарантия безопасности. Файлы не изменяются. Имена и другие идентификаторы могут быть пропущены.'],
 ['Finding list capped','Отчёт ограничен 1000 строками и неполон.']
];
let report=null, aiText='', busy=false, state='ready', extra='';
const lang=()=> $('lang').value;
const tr=k=>(lang()==='ru'?ru[k]:en[k])||defaults[k]||k;
function status(k,e=''){state=k;extra=e;$('status').textContent=tr(k)+e;$('status').classList.toggle('error',k.endsWith('ailed'))}
function sync(){
 const have=!!$('file').files[0];
 for(const id of ['file','template','model','consent','lang'])$(id).disabled=busy;
 $('inspect').disabled=busy||!have;
 $('ai').disabled=busy||!report||!report.ai_sample_chars||!$('consent').checked;
 $('save').disabled=busy||!report;
}
function reset(){
 report=null;aiText='';$('consent').checked=false;
 for(const id of ['summary','filterWrap','limitations','aiResult'])$(id).hidden=true;
 $('findings').replaceChildren();status('ready');sync();
}
function element(tag,text,cls){const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e}
function render(){
 if(!report)return;
 for(const id of ['summary','filterWrap','limitations'])$(id).hidden=false;
 const n=type=>report.findings.filter(f=>f.category===type).reduce((a,b)=>a+b.count,0);
 $('privacyN').textContent=n('privacy');$('formatN').textContent=n('format');$('coverageN').textContent=n('coverage');
 const list=$('findings');list.replaceChildren();
 const selected=report.findings.filter(f=>$('filter').value==='all'||f.category===$('filter').value);
 for(const f of selected){
  const card=element('div','','finding'),top=element('div','','finding-top');
  top.append(element('span',tr(f.category==='privacy'?'privacyN':f.category==='format'?'formatN':'coverageN'),'badge '+f.category),element('b',f.code+' · '+f.count));card.append(top,element('div',lang()==='ru'?(translation[f.code]||f.detail):f.detail));
  if(lang()==='ru'&&['STYLE_DIFF','DIRECT_DIFF','RUN_FORMAT','SECTION_DIFF','METADATA'].includes(f.code))card.append(element('small',f.detail));
  card.append(element('small',f.location));list.append(card);
 }
 if(!selected.length)list.append(element('p',tr('none'),'muted'));
 const limits=$('limitItems');limits.replaceChildren();
 for(const l of report.limitations)limits.append(element('li',lang()==='ru'?(limitTranslations.find(a=>l.startsWith(a[0]))?.[1]||l):l));
 $('aiResult').hidden=!aiText;$('aiText').textContent=aiText;
 sync();
}
function changeLanguage(){document.documentElement.lang=lang();for(const e of document.querySelectorAll('[data-i]'))e.textContent=tr(e.dataset.i);status(state,extra);render()}
function readBase64(file){
 return new Promise((resolve,reject)=>{
  if(!file)return reject(new Error(tr('choose')));
  if(file.size>16*1024*1024)return reject(new Error(tr('size')));
  const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(new Error('File read error.'));reader.readAsDataURL(file);
 });
}
async function request(path){
 const f=$('file').files[0],t=$('template').files[0];
 if(!f)throw new Error(tr('choose'));
 if(t&&f.name.toLowerCase().endsWith('.pdf'))throw new Error(tr('templatePDF'));
 const payload={name:f.name,data:await readBase64(f),template:t?await readBase64(t):null};
 if(path==='review')Object.assign(payload,{model:$('model').value.trim(),language:lang(),consent:$('consent').checked});
 const res=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-DocPreflight-Token':token},body:JSON.stringify(payload),cache:'no-store'});
 const data=await res.json();
 if(!res.ok)throw new Error(data.error||'Local analysis failed.');
 return data;
}
async function run(){
 if(busy)return;
 reset();busy=true;sync();status('running');
 try{report=await request('inspect');status('done');render()}
 catch(e){status('failed',e.message)}
 finally{busy=false;sync()}
}
async function ai(){
 if(busy||!report||!$('consent').checked)return;
 busy=true;aiText='';render();sync();status('aiRunning');
 try{const response=await request('review');aiText=response.suggestions;status('aiDone');render()}
 catch(e){status('aiFailed',e.message)}
 finally{busy=false;sync()}
}
function save(){
 if(!report)return;
 const data={...report,ai_suggestions:aiText||null,notice:'May contain sensitive information. Review before sharing. Not a safety certification.'};
 const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
 const a=document.createElement('a');a.href=url;a.download='docpreflight-report.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
$('file').addEventListener('change',reset);$('template').addEventListener('change',reset);
$('consent').addEventListener('change',sync);$('lang').addEventListener('change',changeLanguage);
$('filter').addEventListener('change',render);$('inspect').addEventListener('click',run);
$('ai').addEventListener('click',ai);$('save').addEventListener('click',save);
$('lang').value=navigator.language.toLowerCase().startsWith('ru')?'ru':'en';changeLanguage();sync();
