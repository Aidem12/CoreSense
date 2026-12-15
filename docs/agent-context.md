# CoreSense: estado

Versión 0.2.0 (antes «Decky Thermal Guardian» 0.1.0).

## Decisiones

- El interruptor de control representa lo que quiere el usuario (`wanted`). El backend reintenta con espera creciente (5 s a 5 min) y explica el motivo de cada parada. Causa sospechada del «se apaga solo»: SteamOS arranca `jupiter-fan-control.service`, que tiene `Conflicts=` con el servicio adaptativo.
- La disponibilidad se comprueba cada 3 s mientras se quiere el control y no está activo (antes 15 s).
- Overlay mediante el mangoapp de Steam: se localiza `MANGOHUD_CONFIGFILE` en `/proc/<pid>/environ`, se escribe en el mismo inodo y se guarda el último nivel de Steam en `steam-overlay.conf` para restaurarlo.
- El TDP se muestra como `custom_text` y solo se reescribe al cambiar.

- Ajuste por rango mínimo–máximo (antes objetivo/límite con banda objetivo −3/+2). El ventilador busca el centro y baja despacio cuando sobra, para no quedarse al máximo dentro del rango (visto en la Deck: 7300 RPM a 60 °C). Los ajustes antiguos vuelven a los valores por defecto (60–72 °C).

## Pendiente de validar en una LCD real

- Que en un juego el ventilador baje hasta la velocidad mínima que sostiene el centro del rango.

- Que el control se reactive solo tras una toma de control de SteamOS, y el mensaje que aparece.
- Que mangoapp recargue la configuración y muestre todas las métricas en horizontal.
- Que al apagar el overlay vuelva el nivel de Steam.
- Botones de registro y de devolver el control.
