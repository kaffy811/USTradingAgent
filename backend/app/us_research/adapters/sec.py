"""SEC structured facts and disclosure indexes. No HTML/PDF parsing or inference."""
import re
from datetime import date, datetime, time, timedelta

from app.core.config import settings
from app.us_research.adapters.common import ET, UTC, evidence_hash, finite_number, result, utc
from app.us_research.contracts import ResearchError
from app.us_research.metrics import missing_metric
from app.us_research.sec_tags import INSTANT_METRICS, TAGS

FINANCIAL_FORMS = {'10-K', '10-K/A', '10-Q', '10-Q/A'}
INDEX_FORMS = FINANCIAL_FORMS | {'8-K', '8-K/A', '20-F', '20-F/A', '6-K', '6-K/A'}
CIK = re.compile(r'^[0-9]{1,10}$')


def validate_user_agent(value):
    # Application identity plus a real-shaped contact address; prohibit header injection.
    if (not isinstance(value, str) or '\r' in value or '\n' in value
            or not re.fullmatch(r'[A-Za-z][A-Za-z0-9 ._()/:-]*\s+<?[A-Za-z0-9.!#$%&\x27*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}>?', value)):
        raise ResearchError('SEC_USER_AGENT_REQUIRED', '请配置应用名称和 SEC 联系邮箱。', 503, False)
    return value


def parse_filings(raw, cutoff):
    cutoff = utc(cutoff)
    recent = raw.get('filings', {}).get('recent', {})
    out = []
    for index, form in enumerate(recent.get('form', [])):
        if form not in INDEX_FORMS:
            continue
        try:
            accepted = recent.get('acceptanceDateTime', [None] * len(recent['form']))[index]
            if accepted:
                stamp = datetime.fromisoformat(accepted.replace('Z', '+00:00'))
                # A timezone-less SEC timestamp is interpreted conservatively in ET.
                stamp = (stamp.replace(tzinfo=ET) if stamp.tzinfo is None else stamp).astimezone(UTC)
            else:
                # A filing date alone cannot prove intraday public availability.
                day = date.fromisoformat(recent['filingDate'][index]) + timedelta(days=1)
                stamp = datetime.combine(day, time.min, ET).astimezone(UTC)
            accession = recent['accessionNumber'][index]
            document = recent['primaryDocument'][index]
            if stamp > cutoff or not re.fullmatch(r'[0-9]{10}-[0-9]{2}-[0-9]{6}', accession):
                continue
            if not re.fullmatch(r'[A-Za-z0-9_.-]+', document) or document in {'.', '..'}:
                continue
            report_date = recent.get('reportDate', [''] * len(recent['form']))[index]
            if report_date:
                date.fromisoformat(report_date)
            out.append({'form': form, 'accession': accession, 'filed_at': stamp.isoformat(),
                        'report_date': report_date or None, 'primary_document': document,
                        'index_only': form not in FINANCIAL_FORMS})
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    # Conflicting metadata for one accession is not safe evidence.
    unique = {}
    for item in out:
        key = item['accession']
        if key in unique and unique[key] != item:
            raise ValueError('Conflicting filing accession')
        unique[key] = item
    return sorted(unique.values(), key=lambda item: (item['filed_at'], item['accession']), reverse=True)


def _period(metric_id, fact):
    end = date.fromisoformat(fact['end'])
    start = date.fromisoformat(fact['start']) if fact.get('start') else None
    if metric_id in INSTANT_METRICS:
        return {'start': None, 'end': end.isoformat(), 'basis': 'instant'} if start is None else None
    if start is None or start > end:
        return None
    days = (end - start).days + 1
    # Bounded buckets support 52/53-week reporting, and reject stubs/ambiguous durations.
    basis = ('Q' if 70 <= days <= 105 else 'FY' if 350 <= days <= 380
             else 'YTD' if 160 <= days <= 200 or 245 <= days <= 295 else None)
    return {'start': start.isoformat(), 'end': end.isoformat(), 'basis': basis} if basis else None


def parse_facts(raw, filings, cik, cutoff):
    cutoff = utc(cutoff)
    if not CIK.fullmatch(str(cik)):
        raise ValueError('Invalid CIK')
    if raw.get('cik') is not None and str(raw['cik']).zfill(10) != str(cik).zfill(10):
        raise ValueError('SEC issuer mismatch')
    documents = {item['accession']: item for item in filings
                 if item['form'] in FINANCIAL_FORMS and utc(item['filed_at']) <= cutoff}
    metrics, sources = [], {}
    gaap = raw.get('facts', {}).get('us-gaap', {})
    for metric_id, tags in TAGS.items():
        groups = {}
        for priority, tag in enumerate(tags):
            for fact in gaap.get(tag, {}).get('units', {}).get('USD', []):
                try:
                    doc = documents.get(fact.get('accn'))
                    if (not doc or fact.get('form') not in FINANCIAL_FORMS
                            or fact['form'].removesuffix('/A') != doc['form'].removesuffix('/A')
                            or not finite_number(fact.get('val'))):
                        continue
                    period = _period(metric_id, fact)
                    if not period or period['end'] > min(cutoff.date(), utc(doc['filed_at']).date()).isoformat():
                        continue
                    if fact.get('filed') and date.fromisoformat(fact['filed']) > cutoff.date():
                        continue
                    key = (period['start'], period['end'], period['basis'], 'USD')
                    groups.setdefault(key, []).append((doc, priority, tag, fact['val'], period))
                except (KeyError, TypeError, ValueError):
                    continue
        candidates = []
        for items in groups.values():
            # Revision time first within an identical period/unit, then tag priority.
            items.sort(key=lambda x: (-utc(x[0]['filed_at']).timestamp(), x[1], x[0]['accession']))
            selected = items[0]
            doc, priority, tag, value, period = selected
            peers = [item for item in items if item[0]['filed_at'] == doc['filed_at'] and item[1] == priority]
            if any(item[3] != value for item in peers):
                continue
            source_id = 'sec_' + doc['accession']
            candidates.append({'metric_id': metric_id, 'value': value, 'unit': 'USD', 'period': period,
                               'as_of': doc['filed_at'], 'status': 'ok', 'source_id': source_id,
                               'tag': tag, 'accession': doc['accession'], 'form': doc['form']})
            sources[source_id] = {'id': source_id, 'provider': 'SEC', 'as_of': doc['filed_at'],
                                 'url': f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/'
                                        f'{doc["accession"].replace("-", "")}/{doc["primary_document"]}'}
        if candidates:
            rank = {'instant': 3, 'Q': 3, 'YTD': 2, 'FY': 1}
            metrics.append(max(candidates, key=lambda item: (item['period']['end'],
                           rank[item['period']['basis']], item['as_of'])))
        else:
            metrics.append(missing_metric(metric_id, 'NO_USD_STANDARD_FACT'))
    used = sorted({item['source_id'] for item in metrics if item['source_id']})
    return {'metrics': metrics, 'sources': [sources[key] for key in used]}


class SECAdapter:
    def __init__(self, http, cache):
        self.http, self.cache = http, cache

    async def fetch_financials(self, security, cutoff, *, force_refresh=False):
        cik = security.get('cik')
        if not cik:
            return result('missing', 'SEC', reason='NO_CIK')
        if not CIK.fullmatch(str(cik)):
            return result('failed', 'SEC', reason='INVALID_CIK')
        cik = str(cik).zfill(10)
        validate_user_agent(settings.sec_user_agent)
        raw = None if force_refresh else await self.cache.get(f'filings:v1:{cik}')
        if raw is None:
            raw = await self.http.get(f'https://data.sec.gov/submissions/CIK{cik}.json', sec=True)
            await self.cache.set(f'filings:v1:{cik}', raw, 900)
        if raw.get('cik') is not None and str(raw['cik']).zfill(10) != cik:
            raise ValueError('SEC issuer mismatch')
        filings = parse_filings(raw, cutoff)
        financial_filings = [item for item in filings if item['form'] in FINANCIAL_FORMS]
        unsupported = sorted({item['form'] for item in filings if item['form'].startswith(('20-F', '6-K'))})
        data = {'metrics': [missing_metric(key, 'NO_STANDARD_TAG') for key in TAGS],
                'sources': [], 'filings': filings,
                'disclosures': [{**item, 'source_id': 'sec_' + item['accession']}
                                for item in filings if item['form'].startswith('8-K')][:10],
                'limitations': ['UNSUPPORTED_FILING_FORM'] if unsupported else [],
                'unsupported_forms': unsupported}
        if not financial_filings:
            return result('missing', 'SEC', data, reason='UNSUPPORTED_FILING_FORM' if unsupported else 'NO_FINANCIAL_FILINGS')
        revision = evidence_hash(financial_filings)
        facts = await self.cache.get(f'facts:v1:{cik}:{revision}')
        if facts is None:
            facts = await self.http.get(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json', sec=True)
            await self.cache.set(f'facts:v1:{cik}:{revision}', facts, 86400)
        data.update(parse_facts(facts, filings, cik, cutoff))
        ok = any(item['status'] == 'ok' for item in data['metrics'])
        return result('ok' if ok else 'missing', 'SEC', data,
                      reason=None if ok else 'NO_USD_STANDARD_FACT',
                      as_of=max(utc(item['filed_at']) for item in financial_filings))
