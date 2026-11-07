/* Reference data for SterlingDiscovery: countries (ISO2, name, map centroid,
   continent, catalogue aliases), language canonicalisation and native-script
   labels. Data only; no DOM, no network. */
(()=>{
 // iso|display name|lat|lon|continent|extra aliases (comma separated, normalised form)
 const COUNTRIES=`us|United States|39|-98|NA|united states of america,usa,united states minor outlying islands
de|Germany|51|10|EU|
fr|France|46|2|EU|
ru|Russia|60|90|EU|russian federation
cn|China|35|104|AS|
gb|United Kingdom|54|-2|EU|united kingdom of great britain and northern ireland,uk,great britain
gr|Greece|39|22|EU|
mx|Mexico|23|-102|NA|
it|Italy|42.8|12.8|EU|
au|Australia|-25|134|OC|
br|Brazil|-10|-52|SA|
ca|Canada|57|-101|NA|
es|Spain|40|-4|EU|
nl|Netherlands|52.2|5.3|EU|
in|India|22|79|AS|
ar|Argentina|-34|-64|SA|
pl|Poland|52|19|EU|
ro|Romania|46|25|EU|
ph|Philippines|12|122|AS|
co|Colombia|4|-73|SA|
tr|Türkiye|39|35|AS|turkey,turkiye
ae|UAE|24|54|AS|united arab emirates
ch|Switzerland|46.8|8.2|EU|
id|Indonesia|-2|118|AS|
cl|Chile|-30|-71|SA|
be|Belgium|50.6|4.6|EU|
rs|Serbia|44|21|EU|
pt|Portugal|39.5|-8|EU|
hu|Hungary|47|19.5|EU|
bg|Bulgaria|42.7|25.5|EU|
at|Austria|47.5|14.5|EU|
ua|Ukraine|49|32|EU|
cz|Czechia|49.8|15.5|EU|czech republic
pe|Peru|-10|-76|SA|
hr|Croatia|45.2|15.5|EU|
dk|Denmark|56|10|EU|
se|Sweden|62|15|EU|
nz|New Zealand|-41|174|OC|
kw|Kuwait|29.3|47.6|AS|
za|South Africa|-29|24|AF|
ie|Ireland|53|-8|EU|
tw|Taiwan|23.7|121|AS|taiwan republic of china
ve|Venezuela|7|-66|SA|bolivarian republic of venezuela
lv|Latvia|57|25|EU|
ec|Ecuador|-1.8|-78|SA|
np|Nepal|28|84|AS|
sk|Slovakia|48.7|19.7|EU|
ba|Bosnia & Herzegovina|44|18|EU|bosnia and herzegovina
fi|Finland|64|26|EU|
ee|Estonia|59|26|EU|
ug|Uganda|1.4|32.3|AF|
il|Israel|31.4|35|AS|
si|Slovenia|46.1|14.9|EU|
uy|Uruguay|-33|-56|SA|
jp|Japan|36|138|AS|
no|Norway|61|9|EU|
lb|Lebanon|33.9|35.9|AS|
do|Dominican Republic|19|-70.5|NA|dominican republic
lt|Lithuania|55.2|24|EU|
al|Albania|41|20|EU|
kr|South Korea|36|128|AS|republic of korea,korea
dz|Algeria|28|3|AF|
th|Thailand|15|101|AS|
gh|Ghana|8|-1|AF|
zm|Zambia|-14|28|AF|
md|Moldova|47|28.5|EU|republic of moldova
af|Afghanistan|34|66|AS|
my|Malaysia|4|102|AS|
ng|Nigeria|9|8|AF|
bo|Bolivia|-17|-65|SA|
gt|Guatemala|15.5|-90.3|NA|
py|Paraguay|-23|-58|SA|
hk|Hong Kong|22.3|114.2|AS|
ao|Angola|-12|18|AF|
lk|Sri Lanka|7.8|80.7|AS|
ci|Côte d'Ivoire|7.5|-5.5|AF|coted ivoire,cote divoire,ivory coast
cy|Cyprus|35|33|EU|
pk|Pakistan|30|70|AS|
sg|Singapore|1.35|103.8|AS|
eg|Egypt|27|30|AF|
by|Belarus|53.7|28|EU|
mw|Malawi|-13.3|34.3|AF|
sv|El Salvador|13.8|-88.9|NA|
sa|Saudi Arabia|24|45|AS|
ma|Morocco|32|-6|AF|
ke|Kenya|0.5|38|AF|
cr|Costa Rica|10|-84|NA|
cm|Cameroon|6|12|AF|
tn|Tunisia|34|9|AF|
pr|Puerto Rico|18.2|-66.5|NA|
mk|North Macedonia|41.6|21.7|EU|republic of north macedonia,macedonia
me|Montenegro|42.7|19.3|EU|
jm|Jamaica|18.1|-77.3|NA|
hn|Honduras|15|-86.5|NA|
kz|Kazakhstan|48|67|AS|
az|Azerbaijan|40.3|47.7|AS|
re|Réunion|-21.1|55.5|AF|reunion
ht|Haiti|19|-72.5|NA|
sn|Senegal|14.5|-14.5|AF|
pa|Panama|8.5|-80|NA|
lu|Luxembourg|49.8|6.1|EU|
jo|Jordan|31|36|AS|
vn|Vietnam|16|107|AS|viet nam
bd|Bangladesh|24|90|AS|
ge|Georgia|42|43.5|AS|
sy|Syria|35|38|AS|syrian arab republic
zw|Zimbabwe|-19|30|AF|
is|Iceland|65|-18|EU|
ir|Iran|32|53|AS|islamic republic of iran
ni|Nicaragua|12.9|-85|NA|
et|Ethiopia|9|39.5|AF|
tt|Trinidad & Tobago|10.5|-61.3|NA|trinidad and tobago
cu|Cuba|21.5|-79.5|NA|
iq|Iraq|33|44|AS|
cw|Curaçao|12.2|-69|NA|curacao
cv|Cabo Verde|16|-24|AF|cape verde
qa|Qatar|25.3|51.2|AS|
tz|Tanzania|-6|35|AF|united republic of tanzania
mg|Madagascar|-19|47|AF|
mo|Macao|22.2|113.5|AS|macau
xk|Kosovo|42.6|20.9|EU|
mz|Mozambique|-18|35|AF|
bb|Barbados|13.2|-59.5|NA|
na|Namibia|-22|17|AF|
gp|Guadeloupe|16.2|-61.6|NA|
va|Vatican City|41.9|12.45|EU|holy see
fj|Fiji|-17.8|178|OC|
fo|Faroe Islands|62|-7|EU|faroe islands
ml|Mali|17|-4|AF|
cd|DR Congo|-3|23|AF|democratic republic of the congo
ye|Yemen|15.5|48|AS|
mt|Malta|35.9|14.4|EU|
mq|Martinique|14.6|-61|NA|
lc|Saint Lucia|13.9|-61|NA|
mu|Mauritius|-20.3|57.6|AF|
am|Armenia|40.2|45|AS|
vc|St Vincent & Grenadines|13.2|-61.2|NA|saint vincent and the grenadines
uz|Uzbekistan|41.4|64.6|AS|
bq|Bonaire|12.2|-68.3|NA|
aq|Antarctica|-80|0|AN|
gy|Guyana|5|-59|SA|
ps|Palestine|31.9|35.2|AS|state of palestine
kh|Cambodia|12.6|105|AS|
mn|Mongolia|47|104|AS|
ky|Cayman Islands|19.3|-81.3|NA|cayman islands
pf|French Polynesia|-17.7|-149.4|OC|
bh|Bahrain|26|50.5|AS|
rw|Rwanda|-2|30|AF|
nc|New Caledonia|-21.3|165.6|OC|
bs|Bahamas|24.5|-77.5|NA|bahamas
vi|US Virgin Islands|18.3|-64.9|NA|
om|Oman|21|57|AS|
aw|Aruba|12.5|-70|NA|
as|American Samoa|-14.3|-170.7|OC|
kg|Kyrgyzstan|41.2|74.8|AS|
kp|North Korea|40|127|AS|democratic peoples republic of korea
tg|Togo|8.6|1|AF|
ly|Libya|27|17|AF|
im|Isle of Man|54.2|-4.5|EU|
gi|Gibraltar|36.1|-5.35|EU|
ad|Andorra|42.5|1.5|EU|
sr|Suriname|4|-56|SA|
ag|Antigua & Barbuda|17.1|-61.8|NA|antigua and barbuda
mc|Monaco|43.7|7.4|EU|
gu|Guam|13.4|144.8|OC|
gd|Grenada|12.1|-61.7|NA|
gf|French Guiana|4|-53|SA|
bm|Bermuda|32.3|-64.8|NA|
ai|Anguilla|18.2|-63|NA|
sm|San Marino|43.9|12.45|EU|
mm|Myanmar|21|96|AS|burma
kn|St Kitts & Nevis|17.3|-62.7|NA|saint kitts and nevis
bn|Brunei|4.5|114.7|AS|brunei darussalam
fk|Falkland Islands|-51.8|-59.5|SA|falkland islands malvinas
gn|Guinea|10.4|-10.9|AF|
sd|Sudan|15.5|30|AF|sudan
dm|Dominica|15.4|-61.4|NA|
gl|Greenland|72|-40|NA|
mv|Maldives|3.2|73.2|AS|
bw|Botswana|-22.3|24.7|AF|
bf|Burkina Faso|12.3|-1.6|AF|
la|Laos|18|103|AS|lao peoples democratic republic
bi|Burundi|-3.4|29.9|AF|
bj|Benin|9.3|2.3|AF|
to|Tonga|-21.2|-175.2|OC|
tm|Turkmenistan|39|59.6|AS|
vg|British Virgin Islands|18.4|-64.6|NA|
vu|Vanuatu|-16|167|OC|
sl|Sierra Leone|8.5|-11.8|AF|
er|Eritrea|15.2|39.8|AF|
bz|Belize|17.2|-88.5|NA|
cf|Central African Rep.|6.6|20.9|AF|central african republic
yt|Mayotte|-12.8|45.2|AF|
ne|Niger|17.6|8|AF|niger
sc|Seychelles|-4.7|55.5|AF|
km|Comoros|-11.9|43.9|AF|comoros
ss|South Sudan|7.9|30|AF|
pm|St Pierre & Miquelon|46.9|-56.3|NA|saint pierre and miquelon
io|British Indian Ocean Terr.|-6.3|71.9|AS|british indian ocean territory
je|Jersey|49.2|-2.1|EU|
so|Somalia|5.2|46.2|AF|
pg|Papua New Guinea|-6.3|143.9|OC|
tf|French Southern Terr.|-49.3|69.3|AN|french southern territories
sh|Saint Helena|-15.9|-5.7|AF|ascension and tristan da cunha saint helena
ax|Åland Islands|60.2|20|EU|aland islands
bt|Bhutan|27.5|90.4|AS|
cx|Christmas Island|-10.5|105.7|AS|
ga|Gabon|-0.8|11.6|AF|
cc|Cocos Islands|-12.2|96.9|AS|cocos keeling islands
nu|Niue|-19|-169.9|OC|
mh|Marshall Islands|7.1|171.2|OC|marshall islands
ki|Kiribati|1.9|-157.4|OC|
cg|Congo|-0.2|15.8|AF|congo
ls|Lesotho|-29.6|28.2|AF|
td|Chad|15.5|18.7|AF|
li|Liechtenstein|47.2|9.55|EU|
gw|Guinea-Bissau|12|-15|AF|guinea bissau
gg|Guernsey|49.45|-2.6|EU|
lr|Liberia|6.4|-9.4|AF|
mf|Saint Martin|18.1|-63|NA|french part saint martin
pw|Palau|7.5|134.6|OC|
wf|Wallis & Futuna|-13.8|-177.2|OC|wallis and futuna
ms|Montserrat|16.7|-62.2|NA|
mr|Mauritania|20|-10|AF|
ws|Samoa|-13.8|-172|OC|
tj|Tajikistan|38.9|71.3|AS|
sb|Solomon Islands|-9.6|160|OC|`;
 const norm=value=>String(value||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/\([^)]*\)/g,' ').replace(/[^a-z0-9]+/g,' ').replace(/\b(the|of)\b/g,' ').replace(/\s+/g,' ').trim();
 const byIso=new Map(),byName=new Map();
 for(const line of COUNTRIES.split('\n')){
  const [iso,name,lat,lon,continent,aliases]=line.split('|');if(iso.length!==2)continue;
  const row={iso,name,lat:+lat,lon:+lon,continent};byIso.set(iso,row);
  for(const alias of [name,...(aliases||'').split(',')])if(alias)byName.set(norm(alias),row);
 }
 const CONTINENTS={AS:'Asia',EU:'Europe',AF:'Africa',NA:'North America',SA:'South America',OC:'Oceania',AN:'Antarctica'};
 /** A catalogue country name, ISO2 code or tvg-id suffix -> country row (or null). */
 function country(value){
  const text=String(value||'').trim();if(!text||text==='XX')return null;
  if(/^[a-z]{2}$/i.test(text))return byIso.get(text.toLowerCase())||null;
  return byName.get(norm(text))||null;
 }
 const flag=iso=>/^[a-z]{2}$/.test(iso||'')?String.fromCodePoint(...[...iso.toUpperCase()].map(c=>0x1f1e6+c.charCodeAt(0)-65)):'🌐';

 // Regional spellings collapse to one language so "american english" and
 // "español mexico" do not split the catalogue into near-duplicate groups.
 const BASE=['english','spanish','portuguese','french','german','italian','dutch','russian','chinese','arabic','hindi','telugu','tamil','kannada','malayalam','marathi','bengali','gujarati','punjabi','urdu','odia','assamese','konkani','sanskrit','nepali','sinhala','greek','polish','romanian','turkish','hungarian','czech','slovak','croatian','serbian','bosnian','slovenian','bulgarian','ukrainian','belarusian','macedonian','albanian','lithuanian','latvian','estonian','finnish','swedish','norwegian','danish','icelandic','irish','welsh','catalan','basque','galician','hebrew','persian','pashto','kurdish','japanese','korean','vietnamese','thai','indonesian','malay','filipino','tagalog','swahili','amharic','somali','hausa','yoruba','igbo','zulu','afrikaans','armenian','georgian','azerbaijani','kazakh','uzbek','mongolian','khmer','lao','burmese','tibetan','maltese','luxembourgish','creole','quechua','latin','esperanto','rajasthani','chhattisgarhi','maithili','bhojpuri','haryanvi','dogri','nagpuri','pahari','garhwali','kumaoni','manipuri','santali','kashmiri','sindhi','tulu','bodo','awadhi','magahi','mizo','khasi','kokborok','nagamese'];
 const ALIAS={castellano:'spanish','español':'spanish',espanol:'spanish',deutsch:'german','français':'french',francais:'french',italiano:'italian','português':'portuguese',portugues:'portuguese',nederlands:'dutch',polski:'polish','русский':'russian',farsi:'persian',mandarin:'chinese',cantonese:'chinese',bahasa:'indonesian',pilipino:'filipino',oriya:'odia',bangla:'bengali',flemish:'dutch',brazilian:'portuguese',moldovan:'romanian','türkçe':'turkish',turkce:'turkish',greek:'greek','ελληνικά':'greek',magyar:'hungarian','čeština':'czech',hrvatski:'croatian',srpski:'serbian','українська':'ukrainian','العربية':'arabic','हिन्दी':'hindi','తెలుగు':'telugu','தமிழ்':'tamil','日本語':'japanese','한국어':'korean','中文':'chinese'};
 const languageCache=new Map();
 function language(value){
  const raw=String(value||'').trim().toLowerCase();if(!raw)return '';
  if(languageCache.has(raw))return languageCache.get(raw);
  let out=ALIAS[raw]||'';
  if(!out){const words=raw.split(/[\s,/()-]+/);out=words.map(w=>ALIAS[w]||(BASE.includes(w)?w:'')).find(Boolean)||'';}
  if(!out&&raw.length<=24&&/^[a-z ]+$/.test(raw))out=raw;
  if(['indian','multi','multilingual','various','international','other','none','unknown','undefined'].includes(out))out='';
  languageCache.set(raw,out);return out;
 }
 // Native names make the language wall readable at a glance in its own script.
 const NATIVE={english:'English',spanish:'Español',portuguese:'Português',french:'Français',german:'Deutsch',italian:'Italiano',dutch:'Nederlands',russian:'Русский',chinese:'中文',arabic:'العربية',hindi:'हिन्दी',telugu:'తెలుగు',tamil:'தமிழ்',kannada:'ಕನ್ನಡ',malayalam:'മലയാളം',marathi:'मराठी',bengali:'বাংলা',gujarati:'ગુજરાતી',punjabi:'ਪੰਜਾਬੀ',urdu:'اردو',odia:'ଓଡ଼ିଆ',assamese:'অসমীয়া',sanskrit:'संस्कृतम्',nepali:'नेपाली',sinhala:'සිංහල',greek:'Ελληνικά',polish:'Polski',romanian:'Română',turkish:'Türkçe',hungarian:'Magyar',czech:'Čeština',slovak:'Slovenčina',croatian:'Hrvatski',serbian:'Српски',bulgarian:'Български',ukrainian:'Українська',hebrew:'עברית',persian:'فارسی',japanese:'日本語',korean:'한국어',vietnamese:'Tiếng Việt',thai:'ไทย',indonesian:'Indonesia',malay:'Melayu',filipino:'Filipino',swahili:'Kiswahili',amharic:'አማርኛ',armenian:'Հայերեն',georgian:'ქართული',swedish:'Svenska',norwegian:'Norsk',danish:'Dansk',finnish:'Suomi',lithuanian:'Lietuvių',latvian:'Latviešu',estonian:'Eesti',albanian:'Shqip',catalan:'Català',irish:'Gaeilge',welsh:'Cymraeg',khmer:'ខ្មែរ',burmese:'မြန်မာ',lao:'ລາວ',tibetan:'བོད་ཡིག',mongolian:'Монгол',kazakh:'Қазақ',azerbaijani:'Azərbaycan',uzbek:'Oʻzbek',pashto:'پښتو',kurdish:'Kurdî',afrikaans:'Afrikaans',zulu:'isiZulu',yoruba:'Yorùbá',hausa:'Hausa',somali:'Soomaali',konkani:'कोंकणी',belarusian:'Беларуская',macedonian:'Македонски',slovenian:'Slovenščina',bosnian:'Bosanski',icelandic:'Íslenska',maltese:'Malti',latin:'Latina',basque:'Euskara',galician:'Galego',tagalog:'Tagalog',rajasthani:'राजस्थानी',chhattisgarhi:'छत्तीसगढ़ी',maithili:'मैथिली',bhojpuri:'भोजपुरी',haryanvi:'हरियाणवी',dogri:'डोगरी',nagpuri:'नागपुरी',pahari:'पहाड़ी',garhwali:'गढ़वाली',kumaoni:'कुमाऊँनी',manipuri:'ꯃꯩꯇꯩꯂꯣꯟ',santali:'ᱥᱟᱱᱛᱟᱲᱤ',kashmiri:'कॉशुर',sindhi:'سنڌي',tulu:'ತುಳು',bodo:'बड़ो',awadhi:'अवधी',magahi:'मगही',angika:'अंगिका',bundeli:'बुंदेली'};
 const title=value=>String(value||'').replace(/(^|[\s(&/-])\p{L}/gu,m=>m.toUpperCase());
 // Tags that only restate format/transport/place are not a "sound".
 const NOISE=/^(radio|online radio|internet radio|web radio|webradio|station|estación|estacion|emisora|fm|am|mw|sw|lw|hf|dab|live|stream|online|hd|hq|music|música|musica|musik|musique|various|variety|misc|other|local|local news and music|community|community radio|public|public radio|india|indian|akashvani|all india radio|air|norteamérica|norteamerica|latinoamérica|latinoamerica|américa|america|europe|asia|africa|méxico|mexico|español|espanol|moi merino|\d+(\.\d+)?|[a-z]{1,2})$/;
 function tag(value){const t=String(value||'').trim().toLowerCase().replace(/\s+/g,' ');return !t||t.length>28||NOISE.test(t)?'':t;}
 // A tag that names a language is a language, not a sound ("telugu" on AIR stations).
 const isLanguage=value=>{const t=String(value||'').trim().toLowerCase();return BASE.includes(t)||Boolean(ALIAS[t]);};
 window.SterlingDiscoveryData={countries:()=>[...byIso.values()],isLanguage,country,countryByIso:iso=>byIso.get(String(iso||'').toLowerCase())||null,continents:CONTINENTS,flag,language,nativeName:l=>NATIVE[l]||title(l),title,tag};
})();
