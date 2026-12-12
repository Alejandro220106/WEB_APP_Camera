"""Pruebas del control de ventiladores y de los sensores simulados."""

import json

from temperatura import control
from temperatura.simulador import IDS, contenido_w1_slave, simular


def test_histeresis_y_falla_segura():
    assert control.decidir(28.1, False) is True
    assert control.decidir(27.5, True) is True
    assert control.decidir(27.5, False) is False
    assert control.decidir(27.0, True) is False
    assert control.decidir(None, False) is True


def test_sensor_ausente_no_corre_las_zonas(tmp_path):
    for sensor, grados in ((IDS[0], 25.0), (IDS[2], 31.0), (IDS[3], 26.0)):
        (tmp_path / sensor).mkdir()
        (tmp_path / sensor / "w1_slave").write_text(contenido_w1_slave(grados))
    zonas = control.leer_zonas(tmp_path, IDS, [False] * 4)
    assert [z["temp"] for z in zonas] == [25.0, None, 31.0, 26.0]
    assert [z["ventilador"] for z in zonas] == [False, True, True, False]


def test_publica_estado_con_forzado_y_falla(tmp_path):
    (tmp_path / "forzar_2").write_text("31")
    (tmp_path / "fallar_4").touch()
    simular(tmp_path, t=0)
    estado = tmp_path / "estado.json"
    control.main(["--w1", str(tmp_path), "--estado", str(estado), "--simular", "--una-vez"])
    datos = json.loads(estado.read_text())
    assert datos["simulado"] is True
    assert datos["zonas"][1]["temp"] == 31.0
    assert datos["zonas"][3]["temp"] is None
