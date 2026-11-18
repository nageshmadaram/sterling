"""Strict parser for NSE participant-wise daily OI, never inferred from trades."""
import csv
import hashlib
import io
from datetime import datetime, time as day_time
from app.services.research_workspace import ResearchError, ResearchUnavailable, IST

COLUMNS = ['Client Type','Future Index Long','Future Index Short','Future Stock Long','Future Stock Short',
           'Option Index Call Long','Option Index Put Long','Option Index Call Short','Option Index Put Short',
           'Option Stock Call Long','Option Stock Put Long','Option Stock Call Short','Option Stock Put Short',
           'Total Long Contracts','Total Short Contracts']


async def fetch_report(requested):
    """Fixed-origin public acquisition; never accepts caller URLs or credentials."""
    import httpx
    url = 'https://nsearchives.nseindia.com/content/nsccl/fao_participant_oi_' + requested.strftime('%d%m%Y') + '.csv'
    try:
        async with httpx.AsyncClient(timeout=12, follow_redirects=False, trust_env=False) as client:
            async with client.stream('GET', url, headers={'Accept': 'text/csv', 'User-Agent': 'Sterling-Research/1'}) as response:
                if response.status_code != 200:
                    raise ResearchUnavailable('NSE participant report is unavailable for this date; no substitute data was saved')
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 1000000:
                        raise ResearchUnavailable('Participant response exceeds the supported size')
        text = raw.decode('utf-8-sig')
    except (httpx.HTTPError, UnicodeError):
        raise ResearchUnavailable('NSE participant source could not be read; no substitute data was saved') from None
    return {**parse_report(text, requested), 'source_url': url}


def parse_report(text, requested):
    if not isinstance(text,str) or len(text.encode())>1000000:
        raise ResearchError('Participant report exceeds the supported size')
    rows=list(csv.reader(io.StringIO(text.lstrip('\ufeff'))))
    if not rows or len(rows)>20:
        raise ResearchError('Participant report is empty or has an unsupported layout')
    title=','.join(rows[0]).strip().rstrip(',').strip()
    if 'as on ' not in title.lower():
        raise ResearchError('Official participant report date is missing')
    raw_date=title[title.lower().index('as on ')+6:].strip().rstrip(',').replace(', ', ',')
    reported=None
    for fmt in ('%b %d,%Y','%B %d,%Y','%d-%b-%Y','%d %b %Y','%d/%m/%Y','%d-%m-%Y'):
        try:reported=datetime.strptime(raw_date,fmt).date();break
        except ValueError:continue
    if reported!=requested:
        raise ResearchError('Participant report date differs from the requested trading date')
    clean=lambda row:[cell.strip() for cell in row[:15]]
    header=next((i for i,row in enumerate(rows) if clean(row)==COLUMNS),None)
    if header is None:
        raise ResearchError('Participant report columns are not recognized')
    participants={}
    for raw in rows[header+1:]:
        if not any(cell.strip() for cell in raw):continue
        row=clean(raw)
        if len(row)!=15 or any(cell.strip() for cell in raw[15:]) or row[0] not in ('Client','DII','FII','Pro','TOTAL') or row[0] in participants or any(not v.isascii() or not v.isdigit() for v in row[1:]):
            raise ResearchError('Malformed or duplicate participant OI row')
        values=[int(v) for v in row[1:]]
        if any(v>9007199254740991 for v in values):raise ResearchError('Participant OI exceeds the supported integer domain')
        if values[-2]!=sum(values[i] for i in (0,2,4,5,8,9)) or values[-1]!=sum(values[i] for i in (1,3,6,7,10,11)):
            raise ResearchError('Participant row totals are inconsistent')
        participants[row[0]]=dict(zip(COLUMNS[1:],values))
    if set(participants)!={'Client','DII','FII','Pro','TOTAL'}:
        raise ResearchError('All participant categories and total row are required')
    for column in COLUMNS[1:]:
        if participants['TOTAL'][column]!=sum(participants[name][column] for name in ('Client','DII','FII','Pro')):
            raise ResearchError('Participant category totals do not reconcile')
    return {'kind':'participants','underlying':'NSE-PARTICIPANTS','exchange':'NFO','source':'nse_participant_oi_daily_csv',
            'report_date':requested.isoformat(),'time_precision':'date_only','asof_ms':int(datetime.combine(requested,day_time(),IST).timestamp()*1000),
            'coverage':'nse_market_wide_categories_not_symbol_specific','columns':COLUMNS[1:],'participants':participants,
            'source_sha256':hashlib.sha256(text.encode()).hexdigest()}
