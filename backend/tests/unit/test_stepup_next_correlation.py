from datetime import datetime,timedelta
from math import exp
from scripts.stepup_next_correlation import ReturnCorrelation


def feed(book,n):
    now=datetime.fromisoformat("2026-12-10T10:00:01+05:30")
    price=100.
    for i in range(n):
        at=now+timedelta(minutes=i)
        price*=exp(.002 if i%2 else -.001)
        book.observe({"A":{"data_eligible":True,"ltp":price,"received_at":at.isoformat()},
                      "B":{"data_eligible":True,"ltp":2*price,"received_at":at.isoformat()}},at)
    return at


def test_missing_overlap_blocks_second_position():
    book=ReturnCorrelation()
    at=feed(book,20)
    assert book.admitted({"symbol":"A","side":"CE"},{"symbol":"B","side":"CE"},at)==(False,None,19)


def test_signed_correlation_uses_only_observed_paired_returns():
    book=ReturnCorrelation()
    at=feed(book,40)
    assert book.admitted({"symbol":"A","side":"CE"},{"symbol":"B","side":"CE"},at)[0] is False
    assert book.admitted({"symbol":"A","side":"CE"},{"symbol":"B","side":"PE"},at)[0] is True
