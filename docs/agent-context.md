# CoreSense: estado

Versión 0.5.0 (antes «Decky Thermal Guardian» 0.1.0).

## Decisiones

- El interruptor de control representa lo que quiere el usuario (`wanted`). El backend reintenta con espera creciente (5 s a 5 min) y explica el motivo de cada parada. Causa sospechada del «se apaga solo»: SteamOS arranca `jupiter-fan-control.service`, que tiene `Conflicts=` con el servicio adaptativo.
- La disponibilidad se comprueba cada 3 s mientras se quiere el control y no está activo (antes 15 s).
- Overlay mediante el mangoapp de Steam: se localiza `MANGOHUD_CONFIGFILE` en `/proc/<pid>/environ`, se escribe en el mismo inodo y se guarda el último nivel de Steam en `steam-overlay.conf` para restaurarlo.
- El TDP se muestra como `custom_text` y solo se reescribe al cambiar.

- (Sustituido) Ajuste por rango mínimo–máximo (antes objetivo/límite con banda objetivo −3/+2). El ventilador busca el centro y baja despacio cuando sobra, para no quedarse al máximo dentro del rango (visto en la Deck: 7300 RPM a 60 °C). Los ajustes antiguos vuelven a los valores por defecto (60–72 °C).

- Curva tipo Fantastic (rango 60–75 °C, 30 % → 80 %, 100 % a máxima +5 °C). Bajo la mínima −3 °C la demanda es 0 y manda Valve, que escribe 0 por debajo de 55 °C (ventilador parado). El agente acepta entonces 0–7300 y no vigila el giro si la última orden fue < 2200. Subida 500 RPM/s (1200 a partir de la máxima), bajada 150 RPM/s con margen de 100 RPM.

- Filtro de picos: se usa la lectura mínima de los últimos `spike` s (8 por defecto), salvo a partir de máxima +5 °C. Sensor configurable (máx, CPU, GPU, promedio). La curva de Valve sigue debajo y reacciona a los picos y por encima de 55 °C (2000 RPM a 55 °C; mínimo de 2000 RPM mientras carga).

- Sin selector de sensor: siempre el más caliente. Subida limitada a 300 RPM/s también sobre la máxima (800 RPM/s solo desde máxima +5 °C).
- Curva en tres partes: fuera del rango la pendiente es `tan(outer_angle) × 4` % por °C (el ángulo tal como se dibuja en la gráfica del panel, 4 px por °C y 1 px por %). Bajo la mínima baja hasta el piso (2200 RPM ≈ 30 %) y ahí decide SteamOS; el control se engancha desde ese punto (`curve_start`) con 3 °C de histéresis.
- Overlay: 1 % y 0,1 % bajos con `fps_metrics=0.01,0.001` de MangoHud. Falta confirmar que el mangoapp de SteamOS lo soporta.
- Perfiles por juego en `profiles.json` (appid → curva). El juego se detecta en `/proc` (`reaper SteamLaunch AppId=N`) cada 5 s; los nombres los da `appStore` en el panel.

## Perfiles adaptativos (0.3.0; sustituye la curva fija salvo en «Propia»)

- `mode` en los ajustes: `silent`, `normal`, `loud`, `beta` («Fuerte» en el panel; igual que `loud` con tope de 5800 RPM), `custom`. Los ajustes sin `mode` de versiones anteriores pasan a `custom`. En el código, «profile» sigue siendo «ajustes propios del juego».
- Control PI lento hacia una temperatura objetivo (`aim`) con mediana de 15 s; la parte integral (`hold`) es la velocidad que necesita el juego y se guarda en `learned.json`.
- Límite máximo 75 °C y tope fijo de 80 °C (decisión del propietario): el techo de RPM se abre poco a poco entre ambos. 90 °C dos lecturas seguidas: máximo rápido.
- La histéresis de 700 RPM de Valve ya solo se aplica a la demanda de Valve; la orden final es el máximo de ambas.
- Se probó en simulación sumar la potencia (feed-forward) y no mejoraba. El límite de frecuencia de GPU queda fuera.
- Registro de partidas (`record.py`): una línea por segundo con juego o control activo, escrita cada minuto. El resumen cabe en una captura de pantalla y así no hace falta el modo Escritorio; el CSV completo se copia a Descargas. Se apaga con la preferencia `record` (activa por defecto): deja de anotar, conserva lo guardado y no afecta a la velocidad aprendida.
- Los valores se eligieron con una planta térmica simulada, no con datos de una Deck.

## Datos reales (0.3.1, LCD, 25–28 dic 2026) y cambios de la 0.3.2

- Days Gone a 11 W: Normal 70 °C y 4680 RPM, Silencioso 74 °C y 4480, SteamOS 76 °C y 4630. No son comparables entre sí: la consola se calentó unos 8 °C entre pruebas a igual consumo y RPM. Para comparar hay que alternar perfiles en tandas de 10 min.
- En Normal y Ruidoso, todas las oscilaciones de 500 RPM o más (16 por hora) venían de CoreSense; en Silencioso, la mayoría de la curva de Valve ante picos de CPU de 1–5 s.
- 0.3.2: temperatura lenta (`APPROACH`) en el tramo bajo el objetivo, bajada de 8 RPM/s (`EASE_DOWN`), regreso gradual a Valve (`LANDING`) y suspensión distinguida de un fallo (`Suspended`). Repitiendo esas partidas con un modelo térmico aproximado bajan las oscilaciones entre un 25 y un 70 %. Validado en la Deck solo en escenas exigentes.
- 0.3.2, alternando perfiles en Days Gone (4 tandas de 4 min, 11 W): `loud` 72,8 °C y 6310 RPM, `beta` 74,5 °C y 5820. El propietario conserva ambos y acepta que el ventilador quede hasta 120 RPM sobre el tope (`OUT_DEADBAND`).

## Idiomas (0.4.0)

- El idioma sale de `SteamClient.Settings.GetCurrentLanguage()` (`spanish` y `latam` → español; el resto → inglés), con `navigator.language` como respaldo. Al cambiar el idioma, Steam se reinicia y el plugin con él.
- El backend sigue escribiendo en español y el panel traduce sus mensajes, también dentro de las líneas del registro. El CSV no se traduce.

## Perfiles personalizables y OLED (0.5.0)

- Se guarda un «book»: `{"mode": en uso, "modes": {perfil: valores}}`, solo con los perfiles que difieren de los del plugin. Cada juego con ajustes propios tiene el suyo. Hasta la 0.4 había unas temperaturas comunes: al actualizar, todos los perfiles las heredan.
- El usuario puede cambiar `cap` y `up` de los perfiles adaptativos. El tope sigue abriéndose hasta 7300 RPM a 80 °C.
- OLED (Galileo): mismo `fancontrol.py` de Valve que la LCD, con `galileo-config.yaml` (depende también de la potencia; umbral de 2000 RPM). Sus huellas van emparejadas con las de la LCD en cada versión (`PROFILE_A`, `PROFILE_B`). BIOS F7G0007 o posterior, como en `bios_compatibility_check`.
- La OLED se probó ejecutando el agente con el código y el perfil reales de Valve sobre sensores simulados. El propietario no tiene OLED: los valores por defecto son los de la LCD y cada usuario los ajusta.

## Pendiente de validar en una OLED real

- Toma de control, devolución a SteamOS (también tras suspender) y ruido de cada perfil.
- Cargas ligeras: SteamOS puede dejar el ventilador parado cerca de 55 °C y CoreSense lo enciende; se evita subiendo «Empieza a».

## Pendiente de validar en una LCD real

- Que el panel tome el idioma de Steam (probado solo con un Steam simulado).

- Perfiles adaptativos: ruido y temperatura de cada uno en juegos reales, y cuántas veces se llega a 80 °C.
- Panel nuevo en el menú rápido: foco con el mando, arrastre de los deslizadores y pausa de las animaciones al cerrarlo.

- Que el perfil se active al abrir el juego y vuelva la curva global al cerrarlo.

- Que abrir Chrome o cargar un juego ya no acelere el ventilador de CoreSense.

- Que bajo la mínima el ventilador pueda pararse sin que el agente lo tome como fallo de giro.

- Que en un juego el ventilador baje hasta la velocidad mínima que sostiene el centro del rango.

- Que el control se reactive solo tras una toma de control de SteamOS, y el mensaje que aparece.
- Que mangoapp recargue la configuración y muestre todas las métricas en horizontal.
- Que al apagar el overlay vuelva el nivel de Steam.
- Botones de registro y de devolver el control.
