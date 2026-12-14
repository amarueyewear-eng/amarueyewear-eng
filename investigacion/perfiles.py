"""Lee métricas públicas de cuentas profesionales de Instagram (Business Discovery, solo lectura).
No publica, no sigue, no escribe a nadie. Salida: una anotación ::notice:: con JSON compacto."""
import json, os, re, statistics, sys, urllib.parse, urllib.request, urllib.error
API = 'https://graph.facebook.com/v27.0'
IG_ID = '17841478376152222'
TOKEN = os.environ['IG_TOKEN']
CAMPOS = ('business_discovery.username({u}){{username,name,biography,website,followers_count,follows_count,media_count,'
          'media.limit(20){{caption,like_count,comments_count,timestamp,media_type,media_product_type}}}}')
def get(u):
    q = urllib.parse.urlencode({'fields': CAMPOS.format(u=u), 'access_token': TOKEN})
    try:
        with urllib.request.urlopen(f'{API}/{IG_ID}?{q}', timeout=30) as r:
            return json.load(r)['business_discovery']
    except urllib.error.HTTPError as e:
        try:
            er = json.load(e)['error']
            m = f"{er.get('code')}/{er.get('error_subcode')}: {er.get('message')}"
        except Exception: m = str(e.code)
        return {'error': m[:200]}
out = []
for u in [l.strip() for l in open(sys.argv[1]) if l.strip() and not l.startswith('#')]:
    d = get(u)
    if 'error' in d:
        out.append({'u': u, 'err': d['error']}); continue
    media = d.get('media', {}).get('data', [])
    f = d.get('followers_count') or 0
    inter = [(m.get('like_count') or 0) + (m.get('comments_count') or 0) for m in media if m.get('like_count') is not None]
    ments = {}
    for m in media:
        for h in re.findall(r'@([A-Za-z0-9_.]+[A-Za-z0-9_])', m.get('caption') or ''):
            ments[h.lower()] = ments.get(h.lower(), 0) + 1
    out.append({'u': d['username'], 'n': d.get('name'), 'f': f, 'fw': d.get('follows_count'), 'mc': d.get('media_count'),
                'bio': (d.get('biography') or '')[:160], 'web': d.get('website'),
                'k': len(inter), 'med': statistics.median(inter) if inter else None,
                'avg': round(sum(inter)/len(inter), 1) if inter else None,
                'er_med': round(100*statistics.median(inter)/f, 2) if inter and f else None,
                'com': round(statistics.mean([m.get('comments_count') or 0 for m in media]), 1) if media else None,
                'last': media[0]['timestamp'][:10] if media else None,
                'reels': sum(1 for m in media if m.get('media_product_type') == 'REELS'),
                'ment': sorted(ments, key=ments.get, reverse=True)[:12]})
print('::notice title=perfiles::' + json.dumps(out, ensure_ascii=False, separators=(',', ':')).replace('%', '%25').replace('\n', ' '))
