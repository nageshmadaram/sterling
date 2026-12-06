from app.services.pcr_history_window import DAY_MS,IST_OFFSET_MS,window,page
import pytest

NOW=1796531234567
def item(t,i,*,created=None,status="candidate",strategy="Intraday"):
    return {"id":format(i,"064x"),"history_ms":t,"created_ms":t if created is None else created,
            "status":status,"strategy":strategy}

def test_default_calendar_days_and_adjacent_ranges():
    w=window(NOW,days=15)
    assert (w.end+IST_OFFSET_MS)%DAY_MS==0 and w.start==w.end-15*DAY_MS
    earlier=window(NOW,until_ms=w.start,as_of_ms=w.snapshot,days=7)
    rows=[item(w.start,1),item(w.start-1,2),item(w.end,3,created=NOW)]
    assert [r["id"] for r in page(rows,w,"All")[0]]==[rows[0]["id"]]
    assert [r["id"] for r in page(rows,earlier,"All")[0]]==[rows[1]["id"]]

def test_stable_pagination_and_snapshot():
    w=window(NOW,days=15)
    rows=[item(w.start+1,i) for i in range(51)]
    first,meta=page(rows,w,"All")
    assert len(first)==50 and meta["matching_count"]==51 and meta["next_cursor"]
    nextw=window(NOW+5000,until_ms=w.end,as_of_ms=w.snapshot,days=15,cursor=meta["next_cursor"])
    late=item(w.start+1,99,created=NOW+1)
    second,m=page(rows+[late],nextw,"All")
    assert len(second)==1 and second[0]["id"] not in {r["id"] for r in first}
    assert m["matching_count"]==51 and m["next_cursor"] is None

def test_counts_distinguish_wait_empty_and_other_horizons():
    w=window(NOW,days=7)
    rows=[item(w.start+1,1,status="wait"),item(w.start+2,2,strategy="Scalp")]
    _,m=page(rows,w,"Intraday")
    assert (m["archive_count"],m["candidate_count"],m["wait_count"])==(2,0,1)
    _,m=page(rows,w,"Dual")
    assert m["archive_count"]==2 and m["matching_count"]==0

def test_bad_windows_and_cursor_fail_closed():
    for kw in ({"days":8},{"as_of_ms":NOW+1},{"until_ms":NOW+2*DAY_MS},{"cursor":"bad"}):
        with pytest.raises(ValueError):window(NOW,**kw)
    w=window(NOW,cursor=str(NOW)+":"+"a"*64)
    with pytest.raises(ValueError):page([],w,"All")


def test_explicit_future_end_requires_frozen_default_midnight():
    w=window(NOW,days=15)
    assert w.end>NOW
    with pytest.raises(ValueError):window(NOW,until_ms=w.end,days=15)
    assert window(NOW+1,until_ms=w.end,as_of_ms=w.snapshot,days=15)==w
    with pytest.raises(ValueError):window(NOW,until_ms=NOW+1,as_of_ms=NOW,days=15)
