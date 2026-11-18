from datetime import date
import pytest
from app.services.research_participants import COLUMNS,parse_report
from app.services.research_workspace import ResearchError


def report():
    rows=['Participant wise Open Interest as on Nov 17,2026',','.join(COLUMNS)]
    for name in ['Client','DII','FII','Pro','TOTAL']:
        q=4 if name=='TOTAL' else 1
        rows.append(','.join([name]+[str(q)]*12+[str(q*6)]*2))
    return '\n'.join(rows)


def test_report_date_categories_totals_and_units():
    r=parse_report(report(),date(2026,11,17))
    assert r['participants']['FII']['Future Index Long']==1
    assert r['participants']['TOTAL']['Total Long Contracts']==24
    assert r['time_precision']=='date_only' and r['coverage'].startswith('nse_market_wide')


@pytest.mark.parametrize('change',[
    lambda s:s.replace('Nov 17','Nov 16'),lambda s:s.replace('Future Index Long','Unknown'),
    lambda s:s.replace('FII,1','FII,-1'),lambda s:s.replace('FII,1','FII,nan'),
    lambda s:s.replace('DII,1','FII,1'),lambda s:s.replace('TOTAL,4','TOTAL,3'),
    lambda s:'<html>unavailable</html>',lambda s:s.replace(',6,6',',5,6'),
])
def test_report_refuses_bad_provenance_shape_and_totals(change):
    with pytest.raises(ResearchError):parse_report(change(report()),date(2026,11,17))
