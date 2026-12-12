"""Lee los 4 DS18B20, decide los ventiladores y publica el estado.

Regla del E1/E2: ventilador encendido por encima de 28 °C; se apaga al bajar a
27 °C (histéresis, para que el relé no "tiemble"). Sin lectura confiable se
enciende: para las aves es peor el calor sin control que ventilar de más.

Cada zona se identifica por el ID de su sensor, no por el orden en que aparece:
si un sensor desaparece, las demás zonas no se corren.

    python3 -m temperatura.control --simular --w1 /run/galeron/w1
"""

import argparse
import json
import os
import time
from pathlib import Path

from temperatura.simulador import IDS, simular

ENCENDER = 28.0
APAGAR = 27.0


def leer_ds18b20(archivo: Path) -> float | None:
    """Grados Celsius, o None si la lectura no es confiable."""
    try:
        linea1, linea2 = archivo.read_text(encoding="ascii").splitlines()[:2]
        if not linea1.strip().endswith("YES"):  # el kernel marca NO si falla el CRC
            return None
        milis = int(linea2.split("t=")[1])
    except (OSError, ValueError, IndexError):
        return None
    # 85 °C es el valor de encendido del sensor, no una medición.
    return None if milis == 85000 else milis / 1000


def decidir(temperatura: float | None, encendido: bool) -> bool:
    """Nuevo estado del ventilador según la lectura y el estado anterior."""
    if temperatura is None or temperatura > ENCENDER:
        return True
    if temperatura <= APAGAR:
        return False
    return encendido


def leer_zonas(carpeta: Path, ids: tuple[str, ...], encendidos: list[bool]) -> list[dict]:
    """Una vuelta de control. Actualiza ``encendidos`` y devuelve las zonas."""
    zonas = []
    for i, sensor in enumerate(ids):
        temperatura = leer_ds18b20(carpeta / sensor / "w1_slave")
        encendidos[i] = decidir(temperatura, encendidos[i])
        zonas.append({"zona": i + 1, "temp": temperatura, "ventilador": encendidos[i]})
    return zonas


def publicar(destino: Path, zonas: list[dict], simulado: bool) -> None:
    """Escribe el estado de forma atómica y legible por la app (otro usuario)."""
    temporal = destino.with_suffix(".tmp")
    estado = {"hora": time.time(), "simulado": simulado, "zonas": zonas}
    temporal.write_text(json.dumps(estado), encoding="utf-8")
    temporal.chmod(0o644)
    os.replace(temporal, destino)


def main(argumentos: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--w1", type=Path, default=Path("/sys/bus/w1/devices"))
    ap.add_argument("--estado", type=Path, default=Path("/run/galeron/estado.json"))
    ap.add_argument("--zonas", default=",".join(IDS), help="IDs de sensor, zona 1 a 4")
    ap.add_argument("--simular", action="store_true", help="genera lecturas ficticias")
    ap.add_argument("--intervalo", type=float, default=2.0)
    ap.add_argument("--una-vez", action="store_true")
    a = ap.parse_args(argumentos)

    ids = tuple(a.zonas.split(","))
    encendidos = [False] * len(ids)
    while True:
        if a.simular:
            simular(a.w1, time.time())
        publicar(a.estado, leer_zonas(a.w1, ids, encendidos), a.simular)
        if a.una_vez:
            return
        time.sleep(a.intervalo)


if __name__ == "__main__":
    main()
