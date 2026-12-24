#!/usr/bin/env python3
"""Publica en Instagram (@amaru.eyewear) las piezas aprobadas de cola.json cuando llega su horario.

Usa la API oficial de Instagram (Content Publishing, Facebook Login: graph.facebook.com).
Lo corre el flujo de GitHub Actions .github/workflows/instagram-publicar.yml varias veces por día.

- Publica cada pieza una sola vez: lo publicado queda en publicados.json (el flujo lo guarda en el repo).
- Solo publica piezas cuyo horario ya pasó y con menos de MAX_ATRASO horas de atraso.
- Condiciones: DUO_FIESTAS (hasta 6/1), DUO_VERANO (7/1 al 28/2), <MODELO> >= N (stock de la tienda pública).
  Si una condición no se puede comprobar, la pieza NO se publica (queda como omitida).
- El token va solo en la cabecera Authorization y nunca se imprime.

Uso: publicar.py [--prueba] [--ahora 2026-12-12T10:35-03:00]
  --prueba: verifica el token, la cuenta y las URL, y muestra qué publicaría, sin publicar nada.
"""
import argparse, datetime as dt, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

API = 'https://graph.facebook.com/v27.0'
IG_ID = os.environ.get('IG_USER_ID', '17841478376152222')
AQUI = os.path.dirname(os.path.abspath(__file__))
COLA = os.path.join(AQUI, 'cola.json')
ESTADO = os.path.join(AQUI, 'publicados.json')
ART = dt.timezone(dt.timedelta(hours=-3))
MAX_ATRASO = dt.timedelta(hours=6)
TIENDA = {  # páginas públicas de producto (solo lectura) para las condiciones de stock
    'RAYMI': ('https://www.amarueyewear.com/productos/anteojos-amaru-raymi/', 313311628),
    'ATAQ': ('https://www.amarueyewear.com/productos/anteojos-amaru-ataq/', 320837674),
    'KUSI': ('https://www.amarueyewear.com/productos/anteojos-amaru-kusi/', 320836643),
    'NAYRA': ('https://www.amarueyewear.com/productos/anteojos-amaru-nayra/', 320837287),
    'KALLPA_NEGRO': ('https://www.amarueyewear.com/productos/anteojos-amaru-kallpa/', 320836022),
    'KALLPA_GRIS': ('https://www.amarueyewear.com/productos/anteojos-amaru-kallpa1/', 320836432),
    'WAYRA': ('https://www.amarueyewear.com/productos/anteojos-amaru-wayra/', 320836952),
}
TOKEN = os.environ.get('IG_TOKEN', '').strip()


class ErrorApi(Exception):
    pass


def api(metodo, ruta, datos=None):
    url = f'{API}/{ruta}'
    cuerpo = None
    if datos and metodo == 'GET':
        url += '?' + urllib.parse.urlencode(datos)
    elif datos:
        cuerpo = urllib.parse.urlencode(datos).encode()
    req = urllib.request.Request(url, data=cuerpo, method=metodo, headers={'Authorization': f'Bearer {TOKEN}'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            err = json.load(e).get('error', {})
        except Exception:
            err = {}
        raise ErrorApi(f"HTTP {e.code} código {err.get('code')}/{err.get('error_subcode')}: {err.get('message', '')[:300]}")


def url_ok(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, method='HEAD'), timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


_stock = {}
def stock(modelo):
    if modelo in _stock:
        return _stock[modelo]
    url, pid = TIENDA[modelo]
    valor = None
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'AMARU publicador Instagram'})
        with urllib.request.urlopen(req, timeout=30) as r:
            pagina = r.read().decode('utf-8', 'replace')
        for crudo in re.findall(r'data-variants="([^"]*)"', pagina):
            try:
                for v in json.loads(html.unescape(crudo)):
                    if int(v.get('product_id', 0)) == pid:
                        valor = 0 if v.get('available') is False else int(v.get('stock') or 0)
                        break
            except Exception:
                continue
            if valor is not None:
                break
    except Exception as e:
        print(f'  aviso: no se pudo leer el stock de {modelo}: {e}')
    _stock[modelo] = valor
    return valor


def condiciones_ok(item, ahora):
    for c in item.get('condiciones', []):
        if c == 'DUO_FIESTAS' and not ahora <= dt.datetime(2027, 1, 6, 23, 59, tzinfo=ART):
            return False, 'Dúo de Fiestas vencido'
        if c == 'DUO_VERANO' and not dt.datetime(2027, 1, 7, tzinfo=ART) <= ahora <= dt.datetime(2027, 2, 28, 23, 59, tzinfo=ART):
            return False, 'Dúo de Verano fuera de fecha'
        # <MODELO>>=N: hay al menos N. <MODELO>==N: la pieza muestra ese número exacto.
        # TOTAL suma los 7 modelos de TIENDA.
        m = re.fullmatch(r'([A-Z_]+)(>=|==)(\d+)', c)
        if m:
            if m.group(1) == 'TOTAL':
                partes = [stock(k) for k in TIENDA]
                s = None if None in partes else sum(partes)
            else:
                s = stock(m.group(1))
            if s is None:
                return False, f'stock de {m.group(1)} sin dato'
            n = int(m.group(3))
            if (m.group(2) == '>=' and s < n) or (m.group(2) == '==' and s != n):
                return False, f'stock de {m.group(1)} = {s}'
    return True, ''


def esperar(contenedor, video):
    for _ in range(30 if video else 10):
        st = api('GET', contenedor, {'fields': 'status_code'}).get('status_code')
        if st == 'FINISHED':
            return
        if st in ('ERROR', 'EXPIRED'):
            raise ErrorApi(f'el contenedor quedó en {st}')
        time.sleep(20 if video else 3)
    raise ErrorApi('el contenedor no terminó de procesarse a tiempo')


def publicar(item):
    tipo, archivos = item['tipo'], item['archivos']
    ids = []
    if tipo == 'STORIES':
        for u in archivos:  # cada archivo es una historia
            video = u.endswith('.mp4')
            c = api('POST', f'{IG_ID}/media', {'media_type': 'STORIES', ('video_url' if video else 'image_url'): u})['id']
            esperar(c, video)
            ids.append(api('POST', f'{IG_ID}/media_publish', {'creation_id': c})['id'])
        return ids
    if tipo == 'IMAGE':
        c = api('POST', f'{IG_ID}/media', {'image_url': archivos[0], 'caption': item['caption']})['id']
        esperar(c, False)
    elif tipo == 'CAROUSEL':
        hijos = []
        for u in archivos:
            h = api('POST', f'{IG_ID}/media', {'image_url': u, 'is_carousel_item': 'true'})['id']
            esperar(h, False)
            hijos.append(h)
        c = api('POST', f'{IG_ID}/media', {'media_type': 'CAROUSEL', 'children': ','.join(hijos), 'caption': item['caption']})['id']
        esperar(c, False)
    elif tipo == 'REELS':
        c = api('POST', f'{IG_ID}/media', {'media_type': 'REELS', 'video_url': archivos[0], 'caption': item['caption'], 'share_to_feed': 'true' if item.get('share_to_feed', True) else 'false'})['id']
        esperar(c, True)
    else:
        raise ErrorApi(f'tipo desconocido {tipo}')
    return [api('POST', f'{IG_ID}/media_publish', {'creation_id': c})['id']]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--prueba', action='store_true')
    ap.add_argument('--ahora')
    a = ap.parse_args()
    ahora = dt.datetime.fromisoformat(a.ahora) if a.ahora else dt.datetime.now(ART)
    cola = json.load(open(COLA, encoding='utf-8'))
    estado = json.load(open(ESTADO, encoding='utf-8')) if os.path.exists(ESTADO) else {}
    if not TOKEN:
        sys.exit('Falta el secreto IG_TOKEN en GitHub (Settings > Secrets and variables > Actions).')
    try:
        cuenta = api('GET', IG_ID, {'fields': 'username'})
        limite = api('GET', f'{IG_ID}/content_publishing_limit', {'fields': 'quota_usage,config'}).get('data', [{}])[0]
    except ErrorApi as e:
        sys.exit(f'El token no sirve para publicar: {e}')
    print(f"Cuenta @{cuenta.get('username')} · publicadas por API en 24 h: {limite.get('quota_usage')} de {limite.get('config', {}).get('quota_total')}")
    if cuenta.get('username') != 'amaru.eyewear':
        sys.exit('El token no corresponde a @amaru.eyewear: no se publica nada.')

    if a.prueba:
        malas = [u for it in cola for u in it['archivos'] if not url_ok(u)]
        print(f'URL de archivos: {sum(len(i["archivos"]) for i in cola) - len(malas)} OK, {len(malas)} con error')
        for u in malas[:10]:
            print('  sin acceso:', u)
        print('Stock de condiciones:', {m: stock(m) for m in TIENDA})

    fallas = 0
    for it in cola:
        cuando = dt.datetime.fromisoformat(it['cuando'])
        if it['id'] in estado or cuando > ahora:
            continue
        if ahora - cuando > MAX_ATRASO:
            estado[it['id']] = {'resultado': 'vencida', 'nota': 'pasaron más de 6 h de su horario'}
            print(f"{it['id']} {it['pieza']}: vencida, no se publica")
            continue
        ok, motivo = condiciones_ok(it, ahora)
        if not ok:
            if motivo.startswith('stock') and 'sin dato' in motivo:
                print(f"{it['id']} {it['pieza']}: en espera ({motivo})")
                continue  # se reintenta en la próxima corrida
            estado[it['id']] = {'resultado': 'omitida', 'nota': motivo}
            print(f"{it['id']} {it['pieza']}: omitida ({motivo})")
            continue
        if a.prueba:
            print(f"{it['id']} {it['pieza']}: se publicaría ahora ({it['tipo']})")
            continue
        try:
            ids = publicar(it)
            estado[it['id']] = {'resultado': 'publicada', 'ids': ids, 'hora': dt.datetime.now(ART).isoformat(timespec='minutes')}
            print(f"{it['id']} {it['pieza']}: PUBLICADA ({it['tipo']})")
        except ErrorApi as e:
            fallas += 1
            print(f"{it['id']} {it['pieza']}: ERROR {e}")
        json.dump(estado, open(ESTADO, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if not a.prueba:
        json.dump(estado, open(ESTADO, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    pend = [i for i in cola if i['id'] not in estado]
    print(f'Pendientes: {len(pend)}. Próxima: {pend[0]["cuando"]} {pend[0]["pieza"]}' if pend else 'Cola terminada.')
    if fallas:
        sys.exit(f'{fallas} pieza(s) con error: se reintentan en la próxima corrida.')


if __name__ == '__main__':
    main()
