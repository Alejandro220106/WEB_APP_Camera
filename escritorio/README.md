# Galerón en vivo · App de escritorio (Windows)

Ventana propia que muestra en vivo las 4 cámaras del galerón, sin abrir el navegador.
Usa WebView2 (el motor de Edge) y muestra la misma página que sirve la Raspberry Pi:
video, reconexión automática y estados son idénticos. **No graba nada.**

## Requisitos

- Windows 10 u 11 con **WebView2** (ya viene instalado; si faltara, se descarga gratis
  desde Microsoft como "WebView2 Runtime").
- Estar en la **red de la pollera** o conectado a **Tailscale**.
- Que la Raspberry Pi (o la VM de pruebas) esté encendida.

## Uso

1. Copiar `GaleronEnVivo.exe` a cualquier carpeta y abrirlo con doble clic.
2. **Primera vez:** intenta `http://127.0.0.1:8080` (la VM de pruebas). Si no responde,
   aparece una pantalla para escribir la dirección correcta, por ejemplo
   `192.168.10.2:8080` en la pollera o `100.x.y.z:8080` por Tailscale.
   Se guarda en `%APPDATA%\GaleronEnVivo\config.json` y no se vuelve a pedir.
3. **F11** activa o desactiva la pantalla completa. **Clic** en una cámara la amplía;
   el botón **Ver las 4** o **Esc** vuelven al mosaico. Con login activo, la primera vez
   pide usuario y contraseña.
4. Se abre **una sola vez**: si ya está abierta, volver a abrirla trae al frente la ventana existente.

### Monitor dedicado

Crear un acceso directo al `.exe` y, en *Propiedades → Destino*, agregar al final
`--pantalla-completa`. Para que abra al encender el equipo, copiar ese acceso directo
en la carpeta que abre `Win + R` → `shell:startup`.

## Problemas comunes

| Síntoma | Solución |
|---|---|
| "Windows protegió su PC" (SmartScreen) | El `.exe` no está firmado. *Más información → Ejecutar de todas formas*. |
| Pantalla "No se pudo conectar con las cámaras" | Revisar que la Pi esté encendida y la red/Tailscale activa; corregir la dirección. |
| Cámaras en "Sin señal" | La app sí llega al servidor; el problema es la cámara o MediaMTX (ver README principal). |
| Cambiar de servidor | Borrar `%APPDATA%\GaleronEnVivo\config.json` y abrir la app de nuevo. |

### "Una directiva de Control de aplicaciones bloqueó este archivo"

En Windows 11 puede aparecer este error (o el `.exe` simplemente no abre). Lo causa el
**Control de aplicaciones inteligente** (*Smart App Control*): bloquea ejecutables que
**no están firmados** y que Microsoft aún no conoce. Cada `.exe` recién compilado es,
para Windows, un archivo nuevo sin reputación, aunque una versión anterior sí abriera.

Opciones, de la más recomendable a la menos:

1. **Firmar el ejecutable** con un certificado de firma de código (tiene costo anual).
   Es la solución definitiva: Windows deja de bloquearlo en todos los equipos.
2. **Desbloquear el archivo:** clic derecho en `GaleronEnVivo.exe` → *Propiedades* →
   marcar **Desbloquear** (si aparece) → *Aceptar*. Sirve cuando el bloqueo viene de
   haberlo descargado de Internet, pero no basta si Smart App Control está activo.
3. **Usar la versión web:** abrir `http://<ip-de-la-pi>:8080` en Edge o Chrome. Es el
   mismo mosaico y no requiere instalar nada.

Desactivar Smart App Control (*Seguridad de Windows → Control de aplicaciones y
navegador*) también lo resuelve, pero **reduce la protección de todo el equipo** y en
varias versiones de Windows 11 no se puede volver a activar sin reinstalar. Es una decisión del
administrador del equipo; no es un paso de instalación de esta app.

## Para el equipo de desarrollo

Correr desde el código (con el entorno del repo activado):

```powershell
pip install -r escritorio\requirements.txt
python escritorio\galeron_escritorio.py
```

Generar el ejecutable (queda en `escritorio\dist\GaleronEnVivo.exe`):

```powershell
.\escritorio\construir.ps1
```

**Publicar una versión:** subir el número en `version.txt`, generar el `.exe` y
adjuntarlo a un *Release* de GitHub (pestaña *Releases → Draft a new release*).
El `.exe` nunca se sube al repositorio.
