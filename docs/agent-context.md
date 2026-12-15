# Decky Thermal Guardian

Proyecto independiente, 0.1.0. El panel consulta el backend y una ventana de 90 muestras. Solo se guardan las temperaturas. La activación es explícita por sesión.

El servicio efímero reutiliza el controlador local de Valve y eleva su demanda de RPM. El temporizador de recuperación de systemd se arma antes del traspaso y sobrevive a la cancelación del arranque. La copia privada en /run incluye el agente y sus módulos. LCD con perfil y controlador reconocidos es el único destino de escritura.

Entrega de fuentes. El propietario ejecuta la compilación, las pruebas y la validación de los fallos en una LCD real. Ver README.
