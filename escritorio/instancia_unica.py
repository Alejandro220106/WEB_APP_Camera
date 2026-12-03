"""Garantiza que la app se abra una sola vez por usuario de Windows.

Se usa un *mutex con nombre* del sistema: el primer proceso lo crea y lo
conserva mientras viva. Windows lo libera solo al terminar el proceso, aunque
se cierre a la fuerza o se caiga, así que nunca queda "trabado".

Si el mutex ya existe, hay otra ventana abierta: se trae al frente y la copia
nueva termina sin abrir nada (evita duplicar sesiones de video y cargar la Pi).
"""

import ctypes
import sys

# "Local\\" = un mutex por sesión de usuario: cuentas distintas no se bloquean entre sí.
NOMBRE_MUTEX = "Local\GaleronEnVivo.InstanciaUnica"
ERROR_ALREADY_EXISTS = 183
SW_RESTORE = 9

# Se guarda a nivel de módulo: si el objeto se liberara, Windows cerraría el mutex.
_mutex = None


def asegurar_instancia_unica(titulo_ventana: str) -> None:
    """Termina el proceso si ya hay otra instancia, tras traer su ventana al frente."""
    global _mutex
    if sys.platform != "win32":
        return  # fuera de Windows (pruebas) no se aplica

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    _mutex = kernel32.CreateMutexW(None, False, NOMBRE_MUTEX)
    if ctypes.get_last_error() != ERROR_ALREADY_EXISTS:
        return  # somos la primera instancia: seguimos normalmente

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.FindWindowW.restype = ctypes.c_void_p
    ventana = user32.FindWindowW(None, titulo_ventana)
    if ventana:
        user32.ShowWindow(ctypes.c_void_p(ventana), SW_RESTORE)  # por si estaba minimizada
        user32.SetForegroundWindow(ctypes.c_void_p(ventana))
    sys.exit(0)
