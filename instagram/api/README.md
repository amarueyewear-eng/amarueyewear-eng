# Publicación automática de Instagram (API oficial)

- `cola.json`: 143 piezas aprobadas por Lucio el 11/12/2026 (134 historias, 6 posts y carruseles, 3 reels) del 12/12/2026 al 31/1/2027. Los 40 posts de Metricool NO están acá.
- `publicar.py`: publica lo que ya llegó a su horario (hasta 6 h de atraso), una sola vez, y lo anota en `publicados.json`.
- `.github/workflows/instagram-publicar.yml`: lo corre a las :05 y :35 de las 10, 12, 13, 19, 20 y 21 h (Argentina). Desde Actions > "Run workflow" se puede hacer una prueba que no publica nada.
- Necesita el secreto `IG_TOKEN` (token de Meta con instagram_basic, instagram_content_publish, pages_show_list y pages_read_engagement) en Settings > Secrets and variables > Actions. El token nunca se escribe en archivos.
- Para frenar todo: Actions > este flujo > "..." > Disable workflow.
