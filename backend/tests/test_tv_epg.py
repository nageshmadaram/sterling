"""XMLTV adapter tests: no live provider traffic or trading authorization."""
from datetime import datetime, timezone
import gzip
import pytest

from app.services import tv_epg

FIXTURE=b'''<?xml version="1.0"?>
<tv>
  <channel id="TV9Telugu.in"><display-name>TV9 Telugu</display-name></channel>
  <channel id="Other.in"><display-name>TV9 Telugu</display-name></channel>
  <channel id="DDNews.in"><display-name>DD News</display-name></channel>
  <programme channel="TV9Telugu.in" start="20261029100000 +0530" stop="20261029110000 +0530">
    <title lang="en">Telugu bulletin</title><desc>Headlines and current events</desc>
  </programme>
  <programme channel="DDNews.in" start="20261029100000 +0530" stop="20261029110000 +0530">
    <title>News hour</title>
  </programme>
  <programme channel="Other.in" start="20261029100000 +0530" stop="20261029110000 +0530">
    <title>No Data</title>
  </programme>
</tv>'''

def test_parse_xmltv_and_exact_match_before_alias():
    current=datetime(2026,10,29,5,0,tzinfo=timezone.utc)
    channels, programmes=tv_epg.parse_xmltv(FIXTURE,current)
    assert tv_epg.match_channel(channels,'TV9Telugu.in','TV9 Telugu')==('tv9telugu.in','tvg-id')
    assert tv_epg.match_channel(channels,'','TV9 Telugu')==(None,None)
    assert tv_epg.match_channel(channels,'','DD News')==('ddnews.in','exact-name')
    assert len(programmes['tv9telugu.in'])==1
    assert programmes['tv9telugu.in'][0]['start']=='2026-10-29T04:30:00+00:00'
    assert programmes['tv9telugu.in'][0]['title']=='Telugu bulletin'
    # Provider gap fillers are not listings.
    assert 'other.in' not in programmes

@pytest.mark.parametrize('stamp',[
    'broken','20261029999999 +0530','20261029120000 +9999',
    '20261029120000 +1260','20261029120000 +0500 garbage'
])
def test_bad_xmltv_dates_are_never_guessed(stamp):
    assert tv_epg.parse_date(stamp) is None

def test_xmltv_rejects_dtd_and_entity_expansion():
    with pytest.raises(ValueError,match='DTD'):
        tv_epg.parse_xmltv(b'<!DOCTYPE tv [<!ENTITY xx "internal">]><tv/>')
    with pytest.raises(ValueError,match='size limit'):
        tv_epg.parse_xmltv(b'x'*(tv_epg.MAX_XML+1))

def test_bounded_decompression_roundtrip_and_bomb_limit(monkeypatch):
    assert tv_epg._expand_gzip(gzip.compress(FIXTURE))==FIXTURE
    monkeypatch.setattr(tv_epg,'MAX_XML',128)
    with pytest.raises(ValueError,match='limit'):
        tv_epg._expand_gzip(gzip.compress(b'x'*10000))

def _state(channels, programmes):
    exact, loose, _fuzzy = tv_epg.name_index(channels, programmes)
    return {'at': datetime.now(timezone.utc).timestamp(), 'channels': channels, 'programmes': programmes,
            'exact': exact, 'loose': loose, 'error': '', 'retry_after': 0.0}

def _rows(title, start, hours=1):
    from datetime import timedelta
    return [{'title': title, 'description': '', 'start': start.isoformat(),
             'stop': (start + timedelta(hours=hours)).isoformat()}]

@pytest.mark.asyncio
async def test_guide_query_uses_mapped_id_and_does_not_invent_programmes(monkeypatch):
    current=datetime.now(timezone.utc).replace(microsecond=0)
    guide=_state({'tv9telugu.in':['TV9 Telugu']},{'tv9telugu.in':_rows('Verified schedule',current,24*365)})
    async def cached():return [('https://guide.example/in.xml.gz',guide)]
    monkeypatch.setattr(tv_epg,'snapshot',cached)
    result=await tv_epg.guide_for('TV9Telugu.in','Incorrect name')
    assert result['status']=='ready' and result['match_method']=='tvg-id'
    assert result['source']=='guide.example'
    assert result['items'][0]['title']=='Verified schedule'
    assert (await tv_epg.guide_for('Unknown','No match'))['status']=='unmatched'

@pytest.mark.asyncio
async def test_iptv_org_feed_suffix_and_decorated_names_match(monkeypatch):
    """Playlist 'TV9Telugu.in@SD' / 'TV9 Telugu (720p)' must reach guide id 'TV9Telugu.in'."""
    current=datetime.now(timezone.utc).replace(microsecond=0)
    primary=_state({'tv9telugu.in':['IN - TV9 Telugu'],'aajtak.in':['IN - Aaj Tak']},
                   {'tv9telugu.in':_rows('News 100',current),'aajtak.in':_rows('Khabar',current)})
    supplement=_state({'v6.news.in':['V6 News'],'zee.telugu.hd.in':['Zee Telugu HD'],
                       'tv9.telugu.news.in':['TV9 Telugu']},
                      {'v6.news.in':_rows('Cinema Talkies',current),'zee.telugu.hd.in':_rows('Serial',current),
                       'tv9.telugu.news.in':_rows('Wrong source',current)})
    async def cached():return [('https://iptv-epg.org/x',primary),('https://m3u-edit.com/x',supplement)]
    monkeypatch.setattr(tv_epg,'snapshot',cached)
    tv9=await tv_epg.guide_for('TV9Telugu.in@SD','TV9 Telugu (720p) [Geo-blocked]')
    assert (tv9['matched_id'],tv9['match_method'],tv9['items'][0]['title'])==('tv9telugu.in','tvg-id','News 100')
    # Built-in channels have no tvg-id: the decorated name still matches the 'IN - ' guide name.
    assert (await tv_epg.guide_for('','Aaj Tak (1080p)'))['matched_id']=='aajtak.in'
    v6=await tv_epg.guide_for('V6News.in@SD','V6 News (576p)')
    assert (v6['matched_id'],v6['match_method'],v6['source'])==('v6.news.in','exact-name','m3u-edit.com')
    zee=await tv_epg.guide_for('ZeeTelugu.in@SD','Zee Telugu (576p)')
    assert (zee['matched_id'],zee['match_method'])==('zee.telugu.hd.in','name')

def test_ambiguous_names_and_listless_channels_are_not_matched():
    current=datetime.now(timezone.utc)
    state=_state({'a.in':['News One'],'b.in':['News One'],'c.in':['Quiet TV'],'d.in':['Quiet TV']},
                 {'a.in':_rows('x',current),'b.in':_rows('y',current),'c.in':_rows('z',current)})
    assert tv_epg.match_sources([('u',state)],'','News One (720p)')[2] is None
    # 'd.in' has no listings, so 'Quiet TV' is unique among listed channels.
    assert tv_epg.match_sources([('u',state)],'','Quiet TV')[2]=='c.in'
    assert tv_epg.match_sources([('u',state)],'d.in','Quiet TV')[2]=='c.in'

def test_external_doctype_is_allowed_but_internal_subset_is_not():
    xml=b'<?xml version="1.0"?><!DOCTYPE tv SYSTEM "xmltv.dtd"><tv><channel id="X.us"><display-name>X</display-name></channel></tv>'
    assert tv_epg.parse_xmltv(xml)[0]=={'x.us':['X']}
    with pytest.raises(ValueError,match='DTD'):
        tv_epg.parse_xmltv(b'<!DOCTYPE tv SYSTEM "x.dtd" [<!ELEMENT tv ANY>]><tv/>')

def test_configured_sources(monkeypatch):
    monkeypatch.delenv('STERLING_TV_EPG_URL',raising=False)
    assert tv_epg.configured_sources()[0]=='https://iptv-epg.org/files/epg-in.xml.gz'
    monkeypatch.setenv('STERLING_TV_EPG_URL','https://a.example/g.xml, https://b.example/g.xml,https://a.example/g.xml')
    assert tv_epg.configured_sources()==['https://a.example/g.xml','https://b.example/g.xml']
    monkeypatch.setenv('STERLING_TV_EPG_URL','off')
    assert tv_epg.configured_sources()==[]

@pytest.mark.asyncio
async def test_one_failing_source_does_not_empty_the_guide(monkeypatch):
    current=datetime.now(timezone.utc).replace(microsecond=0)
    monkeypatch.setenv('STERLING_TV_EPG_URL','https://good.example/g.xml,https://bad.example/g.xml')
    monkeypatch.setattr(tv_epg,'_SOURCES',{})
    async def fetch(url):
        if 'bad' in url: raise ValueError('EPG source did not return XMLTV')
        return {'good.in':['Good TV']},{'good.in':_rows('Listed',current)}
    monkeypatch.setattr(tv_epg,'fetch_guide',fetch)
    result=await tv_epg.guide_for('Good.in@SD','Good TV')
    assert result['status']=='ready' and result['items'][0]['title']=='Listed'
    assert tv_epg._SOURCES['https://bad.example/g.xml']['retry_after']>0

@pytest.mark.asyncio
async def test_stale_guide_keeps_serving_after_a_failed_refresh(monkeypatch):
    current=datetime.now(timezone.utc).replace(microsecond=0)
    url='https://good.example/g.xml'
    monkeypatch.setenv('STERLING_TV_EPG_URL',url)
    old=_state({'good.in':['Good TV']},{'good.in':_rows('Still listed',current)})
    old['at']-=tv_epg.CACHE_SECONDS+60
    monkeypatch.setattr(tv_epg,'_SOURCES',{url:old})
    async def fetch(_):raise ValueError('EPG source unavailable (HTTP 503)')
    monkeypatch.setattr(tv_epg,'fetch_guide',fetch)
    await tv_epg._refresh([url])
    result=await tv_epg.guide_for('Good.in','Good TV')
    assert result['status']=='ready' and 'last successful' in result['message']

@pytest.mark.asyncio
async def test_unconfigured_guide_is_explicit(monkeypatch):
    async def empty():return None
    monkeypatch.setattr(tv_epg,'snapshot',empty)
    result=await tv_epg.guide_for('','Not in guide')
    assert result['status']=='unconfigured' and not result['items']


def _source(channels):
    programmes = {key: [{"title": "Show", "description": "", "start": "2026-11-02T00:00:00+00:00",
                         "stop": "2026-11-02T01:00:00+00:00"}] for key in channels}
    exact, loose, fuzzy = tv_epg.name_index(channels, programmes)
    return ("https://epg.example/x.xml", {"channels": channels, "programmes": programmes,
                                          "exact": exact, "loose": loose, "fuzzy": fuzzy})


def test_transliteration_and_language_suffix_variants_match_one_channel():
    source = _source({"abn.andhra.jyothi.in": ["ABN Andhra Jyothi"], "6.tv.in": ["6 TV"],
                      "4.tv.in": ["4 TV"], "aastha.telugu.in": ["Aastha Telugu"], "aastha.in": ["Aastha"]})
    match = lambda cid, name: tv_epg.match_sources([source], cid, name)[2:]
    assert match("ABNAndhraJyoti.in@SD", "ABN Andhra Jyoti (720p)") == ("abn.andhra.jyothi.in", "fuzzy-name")
    assert match("6TVTelugu.in@SD", "6 TV Telugu (576p)") == ("6.tv.in", "fuzzy-name")
    assert match("4TVNews.in@SD", "4TV News (576p)") == ("4.tv.in", "fuzzy-name")
    # An exact name always wins over the stripped one.
    assert match("", "Aastha Telugu") == ("aastha.telugu.in", "exact-name")


def test_fuzzy_names_never_guess_between_two_channels():
    source = _source({"star.maa.in": ["Star Maa"], "star.mi.in": ["Star Mi"]})
    assert tv_epg.match_sources([source], "", "Star Mee")[2] is None
