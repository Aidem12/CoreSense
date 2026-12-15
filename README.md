# Decky Thermal Guardian

Plugin de Decky Loader para monitorizar CPU, GPU y ventilador. Arranca en monitorización en cada sesión. El objetivo inicial es 63 °C, con banda de 60–65 °C y máxima deseada de 70 °C. La carga de trabajo y la temperatura ambiente pueden impedir que se alcance el objetivo.

## Compilar e instalar

En Windows, con Node.js 22, pnpm 9 (o Corepack) y Python 3 en el PATH, abre PowerShell y ejecuta

```powershell
cd "C:\Users\josev\OneDrive\Documents\Proyectos_Personales\Faut"
powershell -NoProfile -ExecutionPolicy Bypass -File .\build-and-package.ps1
```

En Linux, desde el proyecto, usa `bash build-and-package.sh`. Ambos scripts instalan las dependencias fijadas, comprueban TypeScript, ejecutan Rollup y crean `out/decky-thermal-guardian-v0.1.0.zip`. Para ejecutar los tests con sensores y ventilador simulados, usa `python -m unittest discover -s tests -v` desde la raíz.

Copia el ZIP a la Deck. En modo juego abre **… → Decky → Ajustes → Developer → Install Plugin from ZIP File**. El mismo menú sirve para actualizar después de devolver el control a SteamOS. Como alternativa para una primera instalación en modo escritorio, usa `sudo bash tools/install.sh /ruta/al/ZIP` desde las fuentes. El plugin solicita el permiso root de Decky para gestionar las unidades temporales de systemd.

## Primera prueba en LCD

1. Deja la Deck en reposo, con las rejillas libres. Activa el control actualizado del ventilador en SteamOS y cierra otros gestores de ventilación. Comprueba en el panel que las dos temperaturas y el tacómetro tienen lecturas plausibles. En reposo, SteamOS puede mostrar 0 RPM.
2. Guarda las temperaturas y activa **Control automático**. Observa el giro, las RPM y su tendencia. El algoritmo suaviza la temperatura más alta, anticipa subidas y reduce la velocidad gradualmente. Su demanda va de 2200 a 7300 RPM. El controlador de Valve conserva la posibilidad de pedir más refrigeración para cualquier sensor, incluido el SSD.
3. Pulsa **Devolver el control a SteamOS** antes de probar un juego. Verifica en Konsole que `systemctl is-active jupiter-fan-control.service` devuelve `active`. Si la temperatura sube rápidamente y el ventilador no responde, interrumpe la carga y apaga la consola.

El control físico está limitado a SteamOS LCD Jupiter con BIOS estándar F7A0106 o posterior, sensores disponibles y archivos de Valve reconocidos. OLED, controladores modificados y versiones desconocidas ofrecen monitorización. Las huellas de las versiones admitidas proceden del [paquete fuente de Valve](https://steamdeck-packages.steamos.cloud/archlinux-mirror/sources/jupiter-main/). La validación física en LCD sigue pendiente.

## Recuperación

La instalación y la monitorización solo leen sensores. Al activar el control, el backend valida el código local de Valve y sus dependencias, comprueba el servicio de recuperación en modo de solo lectura y confirma que el temporizador de systemd está activo y esperando. Entonces registra el traspaso en `/run` y solicita el arranque de Guardian. El temporizador revisa el traspaso cada 15 segundos, incluso si el arranque se cancela antes de ejecutar Python y Decky ya se ha cerrado. Se desarma al confirmar la recuperación. Un cambio de más de medio segundo entre el reloj de arranque y el monotónico invalida el permiso tras una suspensión.

Si falta alguna unidad, el temporizador no queda armado o los archivos de Valve no coinciden con una revisión admitida, se mantiene la monitorización. Si hay unidades temporales de una versión anterior, devuelve el control y reinicia la consola antes de activar la nueva versión. Usa el panel para activar el control. La recuperación depende de que el gestor systemd y la interfaz del dispositivo sigan operativos.

systemd detiene el servicio original antes de iniciar la instancia adaptativa del controlador de Valve. Esta instancia conserva las entradas y la curva de fábrica y eleva su petición de RPM cuando hace falta. Decky renueva un permiso de siete segundos. Si pierde el permiso, detecta suspensión, pierde sensores o el giro no responde, la instancia termina. Un watchdog de systemd supervisa además el proceso cada doce segundos.

Al terminar, systemd ejecuta la devolución al controlador integrado (EC) y una unidad independiente intenta restaurar el servicio original. Si faltan sensores se mantiene el EC y se reintenta. La copia de recuperación vive en `/run` y sigue disponible si Decky se cierra o se desinstala el plugin.

Si el panel no responde, ejecuta en la Deck

```sh
sudo systemctl stop decky-thermal-guardian.service
systemctl is-active jupiter-fan-control.service
journalctl -b -u decky-thermal-guardian.service -u decky-thermal-restore.service -n 40
```

Si la recuperación falla, apaga la Deck y vuelve a iniciarla. Las unidades temporales desaparecen al reiniciar. Solo se conservan el objetivo y el límite.
