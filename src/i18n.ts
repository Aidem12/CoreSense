/** Panel language: Spanish when Steam is in Spanish, English for any other language.
 * The Spanish text is the key, so a text without translation does not compile. */
const UI = {
  // index
  "Estado": "Status", "Curva": "Curve", "Overlay": "Overlay",
  "Sin conexión. Reintentando…": "No connection. Retrying…",
  "Leyendo sensores…": "Reading sensors…",
  "Sin conexión · última lectura": "No connection · last reading",
  "De vuelta al menú": "Back to the menu",
  "{name} se cerró. ": "{name} closed. ",
  "{using} · solo este juego": "{using} · this game only",
  // modes
  "Silencioso": "Quiet", "Normal": "Normal", "Ruidoso": "Loud", "Fuerte": "Strong", "Propia": "Custom",
  // status
  "Temperatura de los últimos 90 segundos": "Temperature over the last 90 seconds",
  "Temperatura {temp}, ventilador al {percent} %": "Temperature {temp}, fan at {percent}%",
  "{mode} · media {average}° · máx. {peak}°": "{mode} · avg {average}° · max {peak}°",
  "{rpm} RPM · {count} acelerón · a 80° el {share} %": "{rpm} RPM · {count} surge · at 80° {share}% of the time",
  "{rpm} RPM · {count} acelerones · a 80° el {share} %": "{rpm} RPM · {count} surges · at 80° {share}% of the time",
  "Experimental en OLED. Ajusta cada perfil a tu gusto en Curva.": "Experimental on OLED. Adjust each mode to your liking under Curve.",
  "SteamOS controla el ventilador": "SteamOS controls the fan",
  "Enfriando al máximo": "Cooling at full speed",
  "{name} · en frío decide SteamOS": "{name} · SteamOS decides while cool",
  "Iniciando…": "Starting…", "Activando…": "Turning on…",
  "Reintentando en {seconds} s": "Retrying in {seconds} s",
  "Sin lectura": "No reading", "Fresco": "Cool", "Templado": "Warm", "En rango": "In range",
  "Caliente": "Hot", "Muy caliente": "Very hot", "Parado": "Stopped",
  "Control automático": "Automatic control",
  "Más opciones": "More options",
  "Activar al iniciar": "Turn on at startup",
  "Ocultar": "Hide", "Partidas": "Games", "Registro": "Log",
  "Aún no hay partidas. Juega unos minutos y vuelve.": "No games yet. Play for a few minutes and come back.",
  "No hay partidas guardadas.": "No saved games.",
  "Guardar datos de partidas": "Save game stats", "Temperatura y ventilador": "Temperature and fan",
  "Guardar en Descargas": "Save to Downloads",
  "Guardado en {path}": "Saved to {path}",
  "Sin entradas en este arranque.": "No entries since the console started.",
  "Usar SteamOS": "Use SteamOS",
  "Control devuelto a SteamOS.": "Control returned to SteamOS.",
  "SteamOS ya tenía el control.": "SteamOS already had control.",
  // curve
  "Curva del ventilador según la temperatura": "Fan curve by temperature",
  "Margen del ventilador según la temperatura": "Fan range by temperature",
  "No disponible": "Not available",
  "Activar {name}": "Turn on {name}", "{name} activo": "{name} is on",
  "Guardar cambios": "Save changes", "Guardar": "Save", "Por defecto": "Defaults",
  "Personalizar {name}": "Customize {name}",
  "Giro máximo": "Top speed", "Rapidez al acelerar": "Speed-up rate",
  "Empieza a": "Starts at", "Límite": "Limit",
  "Giro al empezar": "Speed at the start", "Giro en el límite": "Speed at the limit",
  "Ignorar picos": "Ignore spikes", "Caída antes de empezar": "Slope below the start",
  "Solo para este juego": "This game only",
  "Juegos guardados": "Saved games", "Borrar": "Delete", "Borrar {name}": "Delete {name}",
  // overlay
  "Fluidez": "Frames", "Memoria": "Memory", "Batería": "Battery", "Sistema": "System", "CPU": "CPU", "GPU": "GPU",
  "FPS": "FPS", "1 % bajo": "1% low", "0,1 % bajo": "0.1% low", "Frametime": "Frametime",
  "Uso": "Usage", "Temp.": "Temp.", "Energía": "Power", "Frecuencia": "Clock", "RAM": "RAM", "VRAM": "VRAM",
  "Carga": "Charge", "Tiempo": "Time left", "Consumo": "Draw", "TDP": "TDP", "Ventilador": "Fan", "Throttling": "Throttling",
  "Arriba, barra completa": "Top, full width", "Arriba al centro": "Top center", "Arriba a la derecha": "Top right",
  "Abajo, barra completa": "Bottom, full width", "Abajo al centro": "Bottom center", "Abajo a la derecha": "Bottom right",
  "Overlay en pantalla": "On-screen overlay", "Sustituye al de Steam": "Replaces Steam's own",
  "No se encontró el overlay de Steam. En modo juego, elige una vez un nivel en Rendimiento.":
    "Steam's overlay was not found. In Gaming Mode, choose a level once under Performance.",
  "Posición": "Position", "Tamaño de letra": "Font size", "Métricas": "Metrics",
};
export type Text = keyof typeof UI;

/** Messages written by the backend (main.py, coresense/*.py, agent.py), whole or the fixed
 * parts of those with values. tests/test_translations.py checks that none is missing. */
const BACKEND: Record<string, string> = {
  "SteamOS retomó el control del ventilador (por ejemplo, al aplicar sus ajustes). CoreSense lo recupera automáticamente.":
    "SteamOS took back control of the fan (for example, when applying its own settings). CoreSense recovers it automatically.",
  "Comprobando disponibilidad": "Checking availability",
  "No se pudo comprobar la disponibilidad": "Could not check availability",
  "Se perdió un sensor o el ventilador indica un fallo": "A sensor was lost or the fan reports a fault",
  "No se pudo activar el control automático": "Could not turn on automatic control",
  "Recuperación solicitada al supervisor: ": "Recovery requested from the supervisor: ",
  "Valor de perfil inválido": "Invalid profile value",
  "No hay ningún juego en marcha": "No game is running",
  "Juego inválido": "Invalid game",
  "Valor de activación inválido": "Invalid on/off value",
  "Se requieren perfil, temperaturas y velocidades": "Mode, temperatures and speeds are required",
  "Perfil de ventilación desconocido": "Unknown fan mode",
  "Usa números enteros": "Use whole numbers",
  "Filtro de picos de 0–": "Spike filter must be 0–",
  "Inicio de ": "Start must be ",
  " °C y límite al menos ": " °C and the limit at least ",
  " °C superior, hasta ": " °C higher, up to ",
  "Velocidad inicial de 30–90 % y velocidad en el límite igual o superior, hasta 100 %":
    "Starting speed must be 30–90% and the speed at the limit the same or higher, up to 100%",
  "Inclinación fuera del rango de ": "Slope outside the range of ",
  "Giro máximo o rapidez fuera de rango": "Top speed or speed-up rate out of range",
  "Sensor térmico no disponible": "Temperature sensor not available",
  "Tacómetro no disponible": "Fan speed reading not available",
  "Muestreo interrumpido": "Readings were interrupted",
  "systemd rechazó la operación": "systemd rejected the operation",
  "systemd dio una respuesta incompleta": "systemd gave an incomplete answer",
  "Se requiere SteamOS en una Steam Deck con BIOS compatible e interfaz de RPM.":
    "Requires SteamOS on a Steam Deck with a compatible BIOS and fan speed interface.",
  "Faltan permisos de Decky o el supervisor systemd.": "Decky permissions or the systemd supervisor are missing.",
  "Versión o personalización del controlador de Valve sin soporte.": "This version or modification of Valve's fan controller is not supported.",
  "Falta un sensor válido o el ventilador indica un fallo.": "A valid sensor is missing or the fan reports a fault.",
  "Activa el control actualizado del ventilador de SteamOS.": "Turn on the updated fan control in SteamOS.",
  "Hay un servicio de ventilación o recuperación en uso.": "A fan or recovery service is in use.",
  "No se pudo determinar el estado de los servicios de ventilación.": "Could not read the state of the fan services.",
  "Preferencias inválidas": "Invalid preferences",
  "Valor de inicio automático inválido": "Invalid startup value",
  "Valor de datos de partidas inválido": "Invalid game stats value",
  "Overlay inválido": "Invalid overlay",
  "Valor del overlay inválido": "Invalid overlay value",
  "Posición del overlay inválida": "Invalid overlay position",
  "Tamaño de letra fuera de rango": "Font size out of range",
  "Métricas inválidas": "Invalid metrics",
  "Métrica desconocida: ": "Unknown metric: ",
  "Directorio de recuperación sin permisos privados": "The recovery folder does not have private permissions",
  "Hay otra definición de la unidad temporal. Revisa la recuperación y reinicia SteamOS.":
    "There is another definition of the temporary unit. Check the recovery and restart SteamOS.",
  "systemd no reconoce la unidad de recuperación prevista": "systemd does not recognise the expected recovery unit",
  "El watchdog está desactivado": "The watchdog is off",
  "Falta la dependencia de recuperación": "The recovery dependency is missing",
  "La comprobación del servicio de recuperación falló": "The recovery service check failed",
  "La sesión ya está iniciada": "The session is already running",
  "Interfaz del ventilador incompatible": "Incompatible fan interface",
  "Otra sesión conserva el control": "Another session still has control",
  "No se pudo armar la recuperación independiente": "Could not arm the independent recovery",
  "SteamOS dejó de controlar el ventilador": "SteamOS stopped controlling the fan",
  "Caducó o se revocó el permiso de control": "The control permission expired or was revoked",
  "La consola estuvo en suspensión": "The console was asleep",
  "El watchdog del servicio no está activo. Recuperando SteamOS.": "The service watchdog is not active. Returning to SteamOS.",
  "Se perdió la respuesta del controlador. Recuperando SteamOS.": "The controller stopped answering. Returning to SteamOS.",
  "La interfaz de recuperación no está disponible": "The recovery interface is not available",
  "Esperando la parada de CoreSense": "Waiting for CoreSense to stop",
  "SteamOS está cambiando de estado": "SteamOS is changing state",
  "El EC conserva el control hasta que vuelvan los sensores": "The EC keeps control until the sensors are back",
  "SteamOS todavía no tiene un proceso de ventilación": "SteamOS does not have a fan process yet",
  "El controlador de SteamOS todavía no responde": "SteamOS's fan controller is not answering yet",
  "Controlador de Valve desconocido": "Unknown Valve fan controller",
  "Cambió el perfil de Valve": "Valve's profile changed",
  "Cambió el módulo PID de Valve": "Valve's PID module changed",
  "El dispositivo perdió las condiciones de activación": "The device no longer meets the conditions to start",
  "Sesión terminada, suspendida o sin latido de Decky": "Session ended, console asleep or no heartbeat from Decky",
  "Cambió el ventilador o su interfaz": "The fan or its interface changed",
  "El tacómetro no confirma el giro": "The fan does not confirm that it is spinning",
  "Cambió el destino de la orden de RPM": "The target of the fan speed order changed",
  "Demanda de Valve fuera del rango de control": "Valve's demand is outside the control range",
  "Escritura de RPM incompleta": "The fan speed order was not fully written",
};
const LONGEST_FIRST = Object.keys(BACKEND).sort((a, b) => b.length - a.length);

const isSpanish = (name: string) => /^(es\b|spanish|latam)/i.test(name);
let spanish = isSpanish(navigator.language ?? "");

/** Ask Steam for its language. Changing it restarts Steam, and the plugin with it. */
export async function detectLanguage() {
  try {
    const steam = (window as unknown as { SteamClient?: { Settings?: { GetCurrentLanguage?: () => Promise<string> } } }).SteamClient;
    const name = await steam?.Settings?.GetCurrentLanguage?.();
    if (name) spanish = isSpanish(name);
  } catch { /* keep the browser's */ }
}

export function t(text: Text, values: Record<string, string | number> = {}) {
  return (spanish ? text : UI[text]).replace(/\{(\w+)\}/g, (whole, key: string) => String(values[key] ?? whole));
}
/** A backend message or log line. What is not known stays as it came. */
export function said(text: string) {
  if (spanish || !text) return text;
  return BACKEND[text] ?? LONGEST_FIRST.reduce((line, known) => line.split(known).join(BACKEND[known]), text);
}
export const percentUnit = () => spanish ? " %" : "%";
