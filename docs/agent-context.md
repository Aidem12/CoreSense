# CoreSense: estado

Versión 0.2.0 (antes «Decky Thermal Guardian» 0.1.0).

## Decisiones

- El interruptor de control representa lo que quiere el usuario (`wanted`). El backend reintenta con espera creciente (5 s a 5 min) y explica el motivo de cada parada. Causa sospechada del «se apaga solo»: SteamOS arranca `jupiter-fan-control.service`, que tiene `Conflicts=` con el servicio adaptativo.
- La disponibilidad se comprueba cada 3 s mientras se quiere el control y no está activo (antes 15 s).
- Overlay mediante el mangoapp de Steam: se localiza `MANGOHUD_CONFIGFILE` en `/proc/<pid>/environ`, se escribe en el mismo inodo y se guarda el último nivel de Steam en `steam-overlay.conf` para restaurarlo.
- El TDP se muestra como `custom_text` y solo se reescribe al cambiar.

- (Sustituido) Ajuste por rango mínimo–máximo (antes objetivo/límite con banda objetivo −3/+2). El ventilador busca el centro y baja despacio cuando sobra, para no quedarse al máximo dentro del rango (visto en la Deck: 7300 RPM a 60 °C). Los ajustes antiguos vuelven a los valores por defecto (60–72 °C).

- Curva tipo Fantastic (rango 60–75 °C, 30 % → 80 %, 100 % a máxima +5 °C). Bajo la mínima −3 °C la demanda es 0 y manda Valve, que escribe 0 por debajo de 55 °C (ventilador parado). El agente acepta entonces 0–7300 y no vigila el giro si la última orden fue < 2200. Subida 500 RPM/s (1200 a partir de la máxima), bajada 150 RPM/s con margen de 100 RPM.

- Filtro de picos: se usa la lectura mínima de los últimos `spike` s (8 por defecto), salvo a partir de máxima +5 °C. Sensor configurable (máx, CPU, GPU, promedio). La curva de Valve sigue debajo y reacciona a los picos y por encima de 55 °C (2000 RPM a 55 °C; mínimo de 2000 RPM mientras carga).

- Sin selector de sensor: siempre el más caliente. Subida limitada a 300 RPM/s también sobre la máxima (800 RPM/s solo desde máxima +5 °C).
- Perfiles por juego en `profiles.json` (appid → curva). El juego se detecta en `/proc` (`reaper SteamLaunch AppId=N`) cada 5 s; los nombres los da `appStore` en el panel.

## Pendiente de validar en una LCD real

- Que el perfil se active al abrir el juego y vuelva la curva global al cerrarlo.

- Que abrir Chrome o cargar un juego ya no acelere el ventilador de CoreSense.

- Que bajo la mínima el ventilador pueda pararse sin que el agente lo tome como fallo de giro.

- Que en un juego el ventilador baje hasta la velocidad mínima que sostiene el centro del rango.

- Que el control se reactive solo tras una toma de control de SteamOS, y el mensaje que aparece.
- Que mangoapp recargue la configuración y muestre todas las métricas en horizontal.
- Que al apagar el overlay vuelva el nivel de Steam.
- Botones de registro y de devolver el control.
