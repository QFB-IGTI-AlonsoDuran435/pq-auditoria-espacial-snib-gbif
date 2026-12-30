# Auditoría espacial y nomenclatural *Pinus–Quercus* (SNIB–GBIF)

Repositorio de trazabilidad y reproducibilidad para el Artículo 3 (corte de cierre `v1.0.0-audit-pq`), previo a la conciliación interfuente y redes nodulares del Artículo 4.

## Alcance
- Revisión espacial y de cobertura de registros de *Pinus–Quercus* normalizados contra el marco `ecort08gw`.
- Integración de insumos de SNIB-CONABIO ($n = 469{,}057$ en el corte de referencia) y subconjuntos/descargas de GBIF.
- Diagnósticos visuales y scripts de auditoría de denominadores, solapamientos y atípicos geográficos.

## Control de integridad (SHA-256)
- Manifiesto maestro: `manifiesto_articulo3_sha256.txt`
- SHA-256 del manifiesto: `b297291cf12150087562e04ce93dfed02709d5b96c90301b6b71092975bdf0a3`
- Los archivos de gran volumen (paquetes `.zip`, videos `.mp4` y `snib_pq_en_ecort08gw_v1.csv`) se excluyen del repositorio por tamaño y permanecen trazados en el manifiesto.

## Artefactos pendientes (transición a Artículo 4)
- `outputs/gbif_snib_conciliado_v1.csv` — no emitido en este corte.
- `outputs/descartes_auditoria_v1.csv` — no emitido en este corte.

## Verificación local
```cmd
py -c "import hashlib, pathlib; p = pathlib.Path('manifiesto_articulo3_sha256.txt'); print(hashlib.sha256(p.read_bytes()).hexdigest())"
