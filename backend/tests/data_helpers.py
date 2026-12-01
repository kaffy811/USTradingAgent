"""Synthetic provider-shaped fixtures, confined to offline tests."""
import copy
from datetime import datetime, timezone

UTC = timezone.utc
CUTOFF = datetime(2026, 11, 30, 16, 0, tzinfo=UTC)
ACC = '0000000001-26-000001'
SECURITY = {'id': 'synthetic', 'ticker': 'AAPL', 'cik': '0000000001', 'currency': 'USD'}


class MemoryCache:
    def __init__(self):
        self.values = {}

    async def get(self, key):
        return copy.deepcopy(self.values.get(key))

    async def set(self, key, value, ttl):
        self.values[key] = copy.deepcopy(value)


def fact(value=100, start='2026-07-01', end='2026-09-30', accession=ACC, form='10-Q'):
    return {'val': value, 'start': start, 'end': end, 'accn': accession, 'form': form}


def filing(accession=ACC, stamp='2026-11-01T12:00:00+00:00', form='10-Q'):
    return {'accession': accession, 'filed_at': stamp, 'form': form,
            'report_date': '2026-09-30', 'primary_document': 'synthetic.htm'}


def companyfacts(tags):
    return {'cik': 1, 'facts': {'us-gaap': tags}}


def concept(*facts, unit='USD'):
    return {'units': {unit: list(facts)}}


def submissions(*documents):
    return {'cik': '0000000001', 'filings': {'recent': {
        'form': [d['form'] for d in documents],
        'accessionNumber': [d['accession'] for d in documents],
        'primaryDocument': [d['primary_document'] for d in documents],
        'reportDate': [d['report_date'] for d in documents],
        'filingDate': [d['filed_at'][:10] for d in documents],
        'acceptanceDateTime': [d['filed_at'] for d in documents],
    }}}


def millis(stamp):
    return int(datetime.fromisoformat(stamp).timestamp() * 1000)
