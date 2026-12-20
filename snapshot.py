"""Descarga una instantánea de las fuentes y guarda el dato crudo y el procesado.

Uso:  python scripts/snapshot.py            -> data/processed/*.csv
      python scripts/snapshot.py --sample   -> además actualiza data/sample/*.json
"""
import argparse
import json
import sys

from ccf.config import settings
from ccf.data import cleaning, sources


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="actualizar también los datos de muestra")
    args = ap.parse_args()
    try:
        fleet_raw, inc_raw = sources.fetch_fleet(), sources.fetch_incidents()
    except sources.SourceError as exc:
        print(f"No se pudo descargar: {exc}", file=sys.stderr)
        return 1
    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    fleet = cleaning.clean_fleet(fleet_raw)
    inc = cleaning.clean_incidents(inc_raw)
    fleet.to_csv(settings.processed_dir / "fleet.csv", index=False)
    inc.to_csv(settings.processed_dir / "incidents.csv", index=False)
    if args.sample:
        (settings.sample_dir / "fleet_sample.json").write_text(json.dumps(fleet_raw, ensure_ascii=False), "utf-8")
        (settings.sample_dir / "incidents_sample.json").write_text(json.dumps(inc_raw, ensure_ascii=False), "utf-8")
    print(f"Trenes: {len(fleet_raw.get('trains', []))} crudos -> {len(fleet)} limpios")
    print(f"Incidencias: {len(inc_raw.get('incidents', []))} crudas -> {len(inc)} activas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
