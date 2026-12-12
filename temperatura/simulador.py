"""Simulador de 4 sensores DS18B20 (datos ficticios, adaptado del E3).

Escribe archivos con el mismo formato que el kernel crea en
``/sys/bus/w1/devices/28-*/w1_slave``, así el control se prueba sin hardware y
por el mismo camino que usará el sensor real.

Para demostraciones, dentro de la carpeta simulada:
    echo 31 > forzar_2     fija la zona 2 en 31 °C
    touch fallar_4         el sensor de la zona 4 deja de dar lecturas válidas
Se borra el archivo para volver a lo normal.
"""

import math
import os
import random
from pathlib import Path

IDS = ("28-00000a1b2c01", "28-00000a1b2c02", "28-00000a1b2c03", "28-00000a1b2c04")


def crc8_dallas(datos: bytes) -> int:
    """CRC-8 de Maxim/Dallas, el mismo que valida el kernel."""
    crc = 0
    for byte in datos:
        for _ in range(8):
            mezcla = (crc ^ byte) & 0x01
            crc >>= 1
            if mezcla:
                crc ^= 0x8C
            byte >>= 1
    return crc


def contenido_w1_slave(celsius: float, valido: bool = True) -> str:
    """Las 2 líneas de w1_slave: registros del sensor, CRC y temperatura en milésimas."""
    crudo = round(celsius * 16) & 0xFFFF  # 12 bits: pasos de 1/16 °C
    registros = bytes([crudo & 0xFF, crudo >> 8, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10])
    crc = crc8_dallas(registros)
    hexa = " ".join(f"{b:02x}" for b in registros + bytes([crc]))
    con_signo = crudo if crudo < 0x8000 else crudo - 0x10000
    marca = "YES" if valido else "NO"
    return f"{hexa} : crc={crc:02x} {marca}\n{hexa} t={round(con_signo * 1000 / 16)}\n"


def temperatura_zona(carpeta: Path, zona: int, t: float, periodo: float) -> float:
    """Onda suave alrededor de 26.5 °C; cada zona va desfasada y el fondo es más cálido."""
    try:
        return float((carpeta / f"forzar_{zona + 1}").read_text().strip().replace(",", "."))
    except (OSError, ValueError):
        fase = t / periodo * 2 * math.pi + zona * 0.7
        return 26.5 + 0.4 * zona + 2.5 * math.sin(fase) + random.uniform(-0.15, 0.15)  # noqa: S311 (ruido, no es seguridad)


def simular(carpeta: Path, t: float, periodo: float = 900.0) -> None:
    """Escribe una lectura de los 4 sensores para el instante ``t`` (segundos)."""
    for zona, sensor in enumerate(IDS):
        archivo = carpeta / sensor / "w1_slave"
        archivo.parent.mkdir(parents=True, exist_ok=True)
        celsius = temperatura_zona(carpeta, zona, t, periodo)
        falla = (carpeta / f"fallar_{zona + 1}").exists()
        temporal = archivo.with_suffix(".tmp")
        temporal.write_text(contenido_w1_slave(celsius, not falla), encoding="ascii")
        os.replace(temporal, archivo)  # el lector nunca ve un archivo a medias
