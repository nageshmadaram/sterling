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

@pytest.mark.asyncio
async def test_guide_query_uses_mapped_id_and_does_not_invent_programmes(monkeypatch):
    current=datetime.now(timezone.utc)
    future=current.replace(microsecond=0)
    guide={'url':'test','at':future.timestamp(),'error':'','channels':{'tv9telugu.in':['TV9 Telugu']},
           'programmes':{'tv9telugu.in':[{
              'title':'Verified schedule','description':'From source',
              'start':future.isoformat(),'stop':future.replace(year=future.year+1).isoformat()}]}}
    async def cached():return guide
    monkeypatch.setattr(tv_epg,'snapshot',cached)
    result=await tv_epg.guide_for('TV9Telugu.in','Incorrect name')
    assert result['status']=='ready' and result['match_method']=='tvg-id'
    assert result['items'][0]['title']=='Verified schedule'
    assert (await tv_epg.guide_for('Unknown','No match'))['status']=='unmatched'

@pytest.mark.asyncio
async def test_unconfigured_guide_is_explicit(monkeypatch):
    async def empty():return None
    monkeypatch.setattr(tv_epg,'snapshot',empty)
    result=await tv_epg.guide_for('','Not in guide')
    assert result['status']=='unconfigured' and not result['items']
