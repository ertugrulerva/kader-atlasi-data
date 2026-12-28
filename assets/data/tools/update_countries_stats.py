#!/usr/bin/env python3
"""
Kader Atlası — Dünya Bankası Açık Veri API Güncelleme Betiği
=============================================================
Kullanım (proje kök dizininden, ek Python paketi gerektirmez):
    python tools/update_countries_stats.py

Ne Yapar?
- assets/data/countries_stats.json içindeki 42 ülkenin güncel göstergelerini
  Dünya Bankası Açık Veri API'sinden (https://api.worldbank.org/v2) çeker:
    * SP.DYN.LE00.IN  -> lifeExpectancy (yıl)
    * NY.GDP.PCAP.CD  -> gdpPerCapita (USD)
    * SP.URB.TOTL.IN.ZS -> urbanizationRate (%)
    * SE.ADT.LITR.ZS  -> literacyRate (%)
    * SH.H2O.BASW.ZS  -> cleanWaterAccess (%)
    * BAR.SCHL.15UP   -> meanSchoolingYears (yıl, yoksa mevcut değer korunur)
- Ağ hatası, zaman aşımı veya eksik veri durumunda ilgili ülke/gösterge için
  mevcut gömülü değeri koruyarak güvenli yedekleme (fallback) yapar.
- Güncellenen paketi aynı JSON şemasıyla assets/data/countries_stats.json
  dosyasına UTF-8 olarak kaydeder.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

STATS_PATH = Path(__file__).resolve().parent.parent / "assets" / "data" / "countries_stats.json"
API_BASE = "https://api.worldbank.org/v2/country/{code}/indicator/{indicator}?format=json&mrnev=1"
REQUEST_TIMEOUT_SEC = 8

INDICATORS: dict[str, tuple[str, str]] = {
    "lifeExpectancy": ("SP.DYN.LE00.IN", "float1"),
    "gdpPerCapita": ("NY.GDP.PCAP.CD", "int"),
    "urbanizationRate": ("SP.URB.TOTL.IN.ZS", "int"),
    "literacyRate": ("SE.ADT.LITR.ZS", "float1"),
    "cleanWaterAccess": ("SH.H2O.BASW.ZS", "float1"),
    "meanSchoolingYears": ("BAR.SCHL.15UP", "float1"),
}


def fetch_latest_indicator(country_code: str, indicator: str) -> float | None:
    """Dünya Bankası v2 API'den bir ülke/gösterge için en güncel değeri döner."""
    url = API_BASE.format(code=country_code.upper(), indicator=indicator)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "KaderAtlasi-DataUpdater/1.2"},
    )
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SEC) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None

    if not isinstance(payload, list) or len(payload) < 2:
        return None
    rows = payload[1]
    if not isinstance(rows, list) or not rows:
        return None

    for row in rows:
        val = row.get("value") if isinstance(row, dict) else None
        if isinstance(val, (int, float)):
            return float(val)
    return None


def sanitize_value(field: str, raw: float, kind: str) -> int | float | None:
    """Değeri mantıklı aralıklara göre doğrular; aykırıysa None döner."""
    if field == "lifeExpectancy":
        if not (40.0 <= raw <= 100.0):
            return None
    elif field == "gdpPerCapita":
        if not (200.0 <= raw <= 250000.0):
            return None
    elif field in ("urbanizationRate", "literacyRate", "cleanWaterAccess"):
        if not (0.0 <= raw <= 100.0):
            return None
    elif field == "meanSchoolingYears":
        if not (1.0 <= raw <= 20.0):
            return None

    if kind == "int":
        return int(round(raw))
    return round(raw, 1)


def main() -> int:
    if not STATS_PATH.exists():
        print(f"Hata: {STATS_PATH} bulunamadı.", file=sys.stderr)
        return 1

    with STATS_PATH.open("r", encoding="utf-8") as fh:
        data: dict[str, Any] = json.load(fh)

    countries = data.get("countries")
    if not isinstance(countries, list) or not countries:
        print("Hata: JSON içinde 'countries' listesi geçersiz.", file=sys.stderr)
        return 1

    updated_fields = 0
    fallback_fields = 0

    for entry in countries:
        code = str(entry.get("countryCode", "")).strip().upper()
        if not code:
            continue
        print(f"[{code}] Dünya Bankası göstergeleri kontrol ediliyor...")
        for field, (indicator, kind) in INDICATORS.items():
            raw = fetch_latest_indicator(code, indicator)
            sanitized = sanitize_value(field, raw, kind) if raw is not None else None
            if sanitized is not None:
                entry[field] = sanitized
                updated_fields += 1
            else:
                fallback_fields += 1

    data["schemaVersion"] = int(data.get("schemaVersion", 1))
    data["updatedAt"] = dt.date.today().isoformat()
    data["sources"] = ["Dünya Bankası", "DSÖ", "UNESCO"]

    with STATS_PATH.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print(
        f"Tamamlandı: {len(countries)} ülke işlendi "
        f"({updated_fields} alan güncellendi, {fallback_fields} alan güvenli yedekte korundu)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
